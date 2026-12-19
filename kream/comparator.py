"""
kream/comparator.py
마켓플레이스 상품 가격과 Kream 가격을 비교하여 차익 거래 가능 상품을 필터링한다.

필터 조건:
  - trade_count >= MIN_TRADE_COUNT (기본 100)
  - kream_price - marketplace_price >= MIN_PRICE_DIFF (기본 10,000원)
  - Kream 가격이 마켓플레이스 가격보다 비쌀 때만 유효 (마켓플레이스 구매 → Kream 판매)

사이즈 판정(size_status == "verified"): 구매처에 재고가 있고 Kream 즉시구매가가 있는 같은 사이즈만 비교한다.
통과한 사이즈가 없으면 그 행은 결과에서 뺀다. 그 외 상태는 위 모델 단위 판정을 그대로 쓰고 사유만 남긴다.

이 모듈은 순수 동기 함수로만 구성되어 있으며, 비동기 크롤링은 포함하지 않는다.
"""
import logging
from datetime import datetime

from config import MIN_PRICE_DIFF, MIN_TRADE_COUNT
from common.models import (
    SIZE_STATUS_NOT_CHECKED,
    SIZE_STATUS_SIZE_UNMATCHED,
    SIZE_STATUS_UNSUPPORTED_SITE,
    SIZE_STATUS_VERIFIED,
    ArbitrageResult,
    KreamProduct,
    KreamSizeData,
    KreamSizePrice,
    MarketplaceProduct,
    SizeArbitrage,
    SizeData,
)
from kream.parser import model_numbers_match

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 내부 헬퍼
# ---------------------------------------------------------------------------

def effective_price(p: MarketplaceProduct) -> int:
    """sale_price 가 있으면 그것을, 없으면 price 를 반환한다."""
    return p.sale_price if p.sale_price is not None else p.price


def is_opportunity(marketplace_price: int, kream_price: int, trade_count: int) -> bool:
    """
    단일 상품 쌍이 차익 거래 조건을 만족하는지 판단한다.

    Args:
        marketplace_price:  판매가 (원)
        kream_price:  Kream 즉시구매가 (원)
        trade_count:  Kream 거래 체결 수

    Returns:
        조건 충족 시 True
    """
    price_diff = kream_price - marketplace_price
    return trade_count >= MIN_TRADE_COUNT and price_diff >= MIN_PRICE_DIFF


def size_price_candidates(marketplace_price: int, kream_sizes: KreamSizeData) -> list[KreamSizePrice]:
    """재고와 무관하게 Kream 즉시구매가만으로 차익 기준을 넘는 사이즈. 구매처 상품을 열지 말지 정할 때 쓴다."""
    return [
        size
        for size in kream_sizes.sizes
        if size.buy_now_price is not None and size.buy_now_price - marketplace_price >= MIN_PRICE_DIFF
    ]


def judge_sizes(
    marketplace: MarketplaceProduct,
    kream: KreamProduct,
    size_data: SizeData | None,
) -> tuple[str, list[SizeArbitrage], int]:
    """한 (구매처 상품, Kream 상품) 쌍의 (size_status, 차익 사이즈 목록, 구매처에 없는 사이즈 수)를 판정한다.

    Kream 전체 사이즈 키(구매입찰 포함)와 구매처 옵션 키가 하나도 겹치지 않으면 size_unmatched 이고 목록은 비어 있다(모델 단위 판정으로 돌아간다).
    차익 사이즈는 구매처에 재고가 있고 Kream 즉시구매가가 있으며 차익이 MIN_PRICE_DIFF 이상인 사이즈만이고
    price_diff 내림차순이다. size_status 가 verified 가 아니면 목록은 비어 있다.
    """
    kream_sizes = None if size_data is None else size_data.kream_sizes.get(kream.kream_url)
    if kream_sizes is None:
        return SIZE_STATUS_NOT_CHECKED, [], 0
    if kream_sizes.status != SIZE_STATUS_VERIFIED:
        return kream_sizes.status, [], 0
    effective = effective_price(marketplace)
    candidates = size_price_candidates(effective, kream_sizes)
    if not candidates:
        return SIZE_STATUS_VERIFIED, [], 0
    if not marketplace.url:
        return SIZE_STATUS_UNSUPPORTED_SITE, [], 0
    stock = size_data.stock.get(marketplace.url)
    if stock is None:
        return SIZE_STATUS_NOT_CHECKED, [], 0
    if stock.status != SIZE_STATUS_VERIFIED:
        return stock.status, [], 0
    unmatched = sum(1 for size in candidates if size.size not in stock.in_stock)
    if not {size.size for size in kream_sizes.sizes} & stock.in_stock.keys():
        # Kream 전체 사이즈(구매입찰 포함)와 구매처 옵션 키가 하나도 겹치지 않으면 표기 체계가 다른 것이다(예: 구매처 95, Kream M).
        # 같은 표기인데 차익 사이즈만 구매처에 없는 경우와 구별해야 해서 후보가 아닌 전체 키로 본다.
        return SIZE_STATUS_SIZE_UNMATCHED, [], unmatched
    sizes = [
        SizeArbitrage(
            size=size.size,
            kream_buy_now_price=size.buy_now_price,
            price_diff=size.buy_now_price - effective,
            trade_count=size.trade_count_30d,
        )
        for size in candidates
        if stock.in_stock.get(size.size)
    ]
    sizes.sort(key=lambda item: item.price_diff, reverse=True)
    return SIZE_STATUS_VERIFIED, sizes, unmatched


# ---------------------------------------------------------------------------
# 공개 API
# ---------------------------------------------------------------------------

def find_arbitrage(
    marketplace_products: list[MarketplaceProduct],
    kream_products_map: dict[str, list[KreamProduct]],
    size_data: SizeData | None = None,
) -> list[ArbitrageResult]:
    """
    마켓플레이스 상품 목록과 Kream 상품 맵을 비교하여 차익 거래 가능 목록을 반환한다.

    처리 흐름:
    1. 각 MarketplaceProduct에 대해 동일 model_name의 KreamProduct 목록 조회
    2. 모든 (MarketplaceProduct, KreamProduct) 조합에 대해 필터 조건 적용
    3. size_data 에 verified 사이즈 시세가 있으면 사이즈 단위로, 아니면 모델 단위로 판정
    4. 조건 통과 시 ArbitrageResult 생성
    5. price_diff 내림차순 정렬 후 반환

    Args:
        marketplace_products:    크롤러가 수집한 전체 상품 목록
        kream_products_map: {model_name: list[KreamProduct]} 형태의 딕셔너리
        size_data:          사이즈 수집 결과. None 이면 모두 모델 단위로 판정한다.

    Returns:
        차익 거래 가능한 ArbitrageResult 목록 (price_diff 내림차순).
        조건을 만족하는 상품이 없으면 빈 리스트.
    """
    results: list[ArbitrageResult] = []
    checked_at = datetime.now().isoformat(timespec="seconds")

    total_pairs = 0
    passed_pairs = 0
    unmatched_sizes = 0

    for marketplace in marketplace_products:
        kream_list = kream_products_map.get(marketplace.model_name, [])
        if not kream_list:
            logger.debug("[%s] Kream 데이터 없음 — 건너뜀", marketplace.model_name)
            continue

        for kream in kream_list:
            total_pairs += 1
            if not model_numbers_match(marketplace.model_name, kream.model_name):
                logger.warning(
                    "[%s] Kream 모델번호 불일치 — actual=%r, url=%s 건너뜀", marketplace.model_name, kream.model_name, kream.kream_url
                )
                continue

            effective = effective_price(marketplace)
            size_status, sizes, unmatched = judge_sizes(marketplace, kream, size_data)
            unmatched_sizes += unmatched
            if size_status == SIZE_STATUS_VERIFIED:
                if kream.trade_count < MIN_TRADE_COUNT or not sizes:
                    logger.debug(
                        "[%s] 사이즈 필터 탈락 — 차익 사이즈=%s개, 거래량=%s (기준: %s)", marketplace.model_name, len(sizes), kream.trade_count, MIN_TRADE_COUNT
                    )
                    continue
                kream_price = sizes[0].kream_buy_now_price
                price_diff = sizes[0].price_diff
            else:
                kream_price = kream.kream_price
                price_diff = kream_price - effective
                if not is_opportunity(effective, kream_price, kream.trade_count):
                    logger.debug(
                        "[%s] 필터 탈락 — 가격차=%s원 (기준: %s), 거래량=%s (기준: %s)", marketplace.model_name, format(price_diff, ","), format(MIN_PRICE_DIFF, ","), kream.trade_count, MIN_TRADE_COUNT
                    )
                    continue

            passed_pairs += 1
            result = ArbitrageResult(
                model_name=marketplace.model_name,
                marketplace_site=marketplace.site_name,
                marketplace_price=effective,
                kream_price=kream_price,
                price_diff=price_diff,
                trade_count=kream.trade_count,
                marketplace_url=marketplace.url,
                kream_url=kream.kream_url,
                checked_at=checked_at,
                sizes=sizes,
                size_status=size_status,
            )
            results.append(result)
            logger.info(
                "[%s] 차익 발견 — 마켓플레이스(%s)=%s원, Kream=%s원, 차익=%s원, 거래량=%s, 사이즈=%s개(%s)", marketplace.model_name, marketplace.site_name, format(effective, ","), format(kream_price, ","), format(price_diff, ","), kream.trade_count, len(sizes), size_status
            )

    # price_diff 내림차순 정렬 (수익성 높은 순)
    results.sort(key=lambda r: r.price_diff, reverse=True)

    logger.info(
        "비교 완료 — 전체 조합: %s개, 차익 가능: %s개 (거래량 기준: >=%s, 가격차 기준: >=%s원)", total_pairs, passed_pairs, MIN_TRADE_COUNT, format(MIN_PRICE_DIFF, ",")
    )

    if unmatched_sizes:
        logger.info("사이즈 불일치 %s개 — 가격 기준을 넘지만 구매처 옵션에 없는 Kream 사이즈", unmatched_sizes)

    if not results:
        logger.info("차익 거래 가능한 상품이 없습니다.")

    return results
