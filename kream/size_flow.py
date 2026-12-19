"""
kream/size_flow.py
검증을 통과한 Kream 상품마다 사이즈 시세를 읽고, 차익 가능성이 있는 구매처 상품만 열어 사이즈별 재고를 읽는다.

main 이 청크마다 Kream 검색과 같은 브라우저 세션 안에서 collect_size_data 를 호출한다.
결과는 SizeData 에 채워지며, 중간에 차단돼 예외가 올라와도 그때까지 읽은 값은 남는다.
"""
import logging
from datetime import date

from common.marketplace_stock import read_marketplace_stock
from common.models import (
    SIZE_STATUS_KREAM_LOGGED_OUT,
    SIZE_STATUS_VERIFIED,
    KreamProduct,
    KreamSizeData,
    MarketplaceProduct,
    SizeData,
)
from config import MIN_TRADE_COUNT
from kream.comparator import effective_price, size_price_candidates
from kream.crawler import init_kream_page
from kream.parser import model_numbers_match
from kream.sizes import KreamLoggedOutError, read_kream_sizes

logger = logging.getLogger(__name__)

SizeCandidate = tuple[KreamProduct, list[MarketplaceProduct]]


def _size_candidates(
    kream_products_map: dict[str, list[KreamProduct]],
    marketplace_products: list[MarketplaceProduct],
) -> list[SizeCandidate]:
    """사이즈를 읽을 (Kream 상품, 같은 모델의 구매처 상품들). 거래량이 MIN_TRADE_COUNT 미만이면 뺀다."""
    marketplace_by_model: dict[str, list[MarketplaceProduct]] = {}
    for product in marketplace_products:
        marketplace_by_model.setdefault(product.model_name, []).append(product)
    candidates: list[SizeCandidate] = []
    seen_urls: set[str] = set()
    for model_name, kream_list in kream_products_map.items():
        for kream in kream_list:
            matched = [
                product
                for product in marketplace_by_model.get(model_name, [])
                if model_numbers_match(product.model_name, kream.model_name)
            ]
            if kream.trade_count < MIN_TRADE_COUNT or not matched or kream.kream_url in seen_urls:
                continue
            seen_urls.add(kream.kream_url)
            candidates.append((kream, matched))
    return candidates


async def _collect_kream_sizes(
    page, candidates: list[SizeCandidate], size_data: SizeData, today: date
) -> None:
    """로그아웃을 만나면 WARNING 한 번 남기고, 남은 상품 모두를 kream_logged_out 으로 표시한 뒤 멈춘다."""
    for index, (kream, _) in enumerate(candidates):
        logger.info("[%s] Kream 사이즈 수집: %s", kream.model_name, kream.kream_name)
        try:
            size_data.kream_sizes[kream.kream_url] = await read_kream_sizes(page, kream.kream_url, today)
        except KreamLoggedOutError as exc:
            logger.warning("Kream 로그아웃 상태 — 이번 실행의 사이즈 수집을 멈춥니다: %s", exc)
            for remaining, _ in candidates[index:]:
                size_data.kream_sizes[remaining.kream_url] = KreamSizeData(status=SIZE_STATUS_KREAM_LOGGED_OUT)
            return


async def _collect_marketplace_stock(page, candidates: list[SizeCandidate], size_data: SizeData) -> None:
    """Kream 즉시구매가만으로 차익 기준을 넘는 사이즈가 있는 구매처 상품만 열어 재고를 읽는다."""
    for kream, marketplace_products in candidates:
        kream_sizes = size_data.kream_sizes.get(kream.kream_url)
        if kream_sizes is None or kream_sizes.status != SIZE_STATUS_VERIFIED:
            continue
        for product in marketplace_products:
            if not product.url or product.url in size_data.stock:
                continue
            if not size_price_candidates(effective_price(product), kream_sizes):
                continue
            logger.info("[%s] 구매처 재고 확인: %s (%s)", kream.model_name, product.product_name, product.site_name)
            size_data.stock[product.url] = await read_marketplace_stock(page, product)


async def collect_size_data(
    context,
    kream_products_map: dict[str, list[KreamProduct]],
    marketplace_products: list[MarketplaceProduct],
    size_data: SizeData,
    today: date | None = None,
) -> None:
    """청크의 사이즈 시세와 구매처 재고를 size_data 에 채운다. 읽을 상품이 없으면 브라우저를 건드리지 않는다.

    Kream 검색이 쓰던 작업 탭을 닫고 Kream 메인을 다시 열어 같은 세션의 탭 하나로 이어간다.
    CrawlBlockedError 는 삼키지 않는다.
    """
    candidates = _size_candidates(kream_products_map, marketplace_products)
    if not candidates:
        logger.info("사이즈를 읽을 Kream 상품 없음 — 건너뜁니다")
        return
    logger.info("사이즈 수집 시작 — Kream 상품 %s개", len(candidates))
    await context.close_work_page()
    page = await init_kream_page(context)
    await _collect_kream_sizes(page, candidates, size_data, today or date.today())
    await _collect_marketplace_stock(page, candidates, size_data)
