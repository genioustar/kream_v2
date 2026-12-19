"""
common/marketplace_stock.py
구매처 상품 페이지에서 사이즈별 재고를 읽는다.

사이트는 MarketplaceProduct.url 의 호스트로 판별하고, 지원하지 않는 사이트는 unsupported_site 로 돌려준다.
네이버·무신사는 브라우저 페이지를 열고, SSF SHOP 은 서버 렌더 HTML 을 HTTP 로 읽는다.
파싱 함수(stock_from_option_texts, parse_ssf_options)는 문자열만 다루는 순수 함수다.
차단 응답(CrawlBlockedError)은 삼키지 않는다.
"""
import logging
from collections.abc import Awaitable, Callable
from html.parser import HTMLParser
from urllib.parse import urlsplit

import config
from common.models import (
    SIZE_STATUS_MARKETPLACE_UNREADABLE,
    SIZE_STATUS_NO_SIZE_OPTIONS,
    SIZE_STATUS_UNSUPPORTED_SITE,
    SIZE_STATUS_VERIFIED,
    MarketplaceProduct,
    MarketplaceStock,
)
from common.pacing import CrawlBlockedError, check_response, pause
from common.sizes import normalize_size
from naver.diagnostics import PAGE_MARKERS_JS, classify_page_markers
from ssfshop.crawler import _fetch_html_async

logger = logging.getLogger(__name__)

SITE_NAVER = "naver"
SITE_MUSINSA = "musinsa"
SITE_SSFSHOP = "ssfshop"

PAGE_LOAD_TIMEOUT_MS = 60_000
OPTION_WAIT_TIMEOUT_MS = 15_000
PAGE_SETTLE_MS = 1_500
STOCK_PAUSE_REASON = "구매처 재고 확인 전 대기"
SOLD_OUT_MARK = "(품절)"

# 네이버: "옵션 선택" 아래 "사이즈" 버튼을 누르면 목록이 열린다. 색상 등 다른 단이 같이 있으면 이번 범위 밖이다.
NAVER_SIZE_LABEL = "사이즈"
NAVER_OTHER_OPTION_LABELS = ("색상", "컬러")
# 열린 옵션 목록의 항목. 사이트마다 DOM 이 달라 따로 둔다(2026-12-07 ego lite 실측).
# 네이버는 role 기반 목록이고, 무신사는 .static-dropdown-menu 안 styled-components 클래스(SelectedOption__SelectOptionItemContainer-sc-...) 항목이다.
NAVER_OPTION_ITEM_SELECTOR = "[role='option'], ul[role='listbox'] > li"
MUSINSA_OPTION_ITEM_SELECTOR = '.static-dropdown-menu div[class*="SelectOptionItemContainer"]'
# 무신사: 옵션마다 이 버튼이 하나씩 있다.
MUSINSA_OPEN_LIST_SELECTOR = 'button[aria-label="선택 목록 열기"]'
# 네이버 페이지에서 계정 보호·로그인·보안 확인으로 분류되는 상태. 자동으로 넘기지 않고 실행을 멈춘다.
NAVER_BLOCKING_REASONS = frozenset({"account_protection", "login_required", "security_challenge"})

SSF_ITEM_CLASS = "select-item"
SSF_VALUE_CLASS = "select-value"
SSF_ON_SALE_STATUS = "SALE_PROGRS"
SSF_BOX_INDEX_ATTR = "boxindex"

_LABELS_JS = (
    "(names) => [...document.querySelectorAll('a,button')]"
    ".map((el) => (el.innerText || '').trim()).filter((text) => names.includes(text))"
)
_CLICK_LABEL_JS = (
    "(label) => { const el = [...document.querySelectorAll('a,button')]"
    ".find((node) => (node.innerText || '').trim() === label);"
    " if (!el) return false; el.click(); return true; }"
)


# ---------------------------------------------------------------------------
# 순수 파싱
# ---------------------------------------------------------------------------

def marketplace_site(url: str | None) -> str | None:
    """상품 URL 의 호스트로 사이트를 판별한다. 모르는 호스트나 URL 없음은 None."""
    if not url:
        return None
    host = (urlsplit(url).hostname or "").lower()
    for suffix, site in (
        ("naver.com", SITE_NAVER),
        ("musinsa.com", SITE_MUSINSA),
        ("ssfshop.com", SITE_SSFSHOP),
    ):
        if host == suffix or host.endswith("." + suffix):
            return site
    return None


def stock_from_option_texts(texts: list[str]) -> MarketplaceStock:
    """옵션 목록 항목 텍스트("250 (품절)", "240 ... 4개 남음")를 사이즈별 재고로 바꾼다.

    사이즈로 해석되는 항목이 없으면 no_size_options 다. 같은 사이즈가 두 번 나오면 모두 재고 있음일 때만 재고 있음이다.
    """
    in_stock: dict[str, bool] = {}
    for text in texts:
        size = normalize_size(text)
        if size is None:
            continue
        available = SOLD_OUT_MARK not in text
        in_stock[size] = in_stock.get(size, True) and available
    if not in_stock:
        return MarketplaceStock(status=SIZE_STATUS_NO_SIZE_OPTIONS)
    return MarketplaceStock(status=SIZE_STATUS_VERIFIED, in_stock=in_stock)


class _SsfOptionParser(HTMLParser):
    """li.select-item 안의 a.select-value[optcd][statcd] 를 모은다. script 안의 템플릿 문자열은 태그로 보지 않는다."""

    def __init__(self) -> None:
        super().__init__()
        self._inside_item = False
        self.box_indexes: set[str] = set()
        self.options: list[tuple[str, str]] = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        classes = (values.get("class") or "").split()
        if tag == "li" and SSF_ITEM_CLASS in classes:
            self._inside_item = True
            # 배송 방법 항목(data="GNRL_DLV")처럼 boxindex 가 없는 항목은 옵션 단이 아니다.
            box_index = values.get(SSF_BOX_INDEX_ATTR)
            if box_index:
                self.box_indexes.add(box_index)
        elif tag == "a" and self._inside_item and SSF_VALUE_CLASS in classes:
            option_code = values.get("optcd")
            status_code = values.get("statcd")
            if option_code is not None and status_code is not None:
                self.options.append((option_code, status_code))

    def handle_endtag(self, tag):
        if tag == "li":
            self._inside_item = False


def parse_ssf_options(html: str) -> MarketplaceStock:
    """SSF SHOP 상품 HTML 의 옵션 속성을 사이즈별 재고로 바꾼다.

    같은 항목이 일반 목록과 플로팅 목록에 두 번 나오므로 optcd 로 합친다.
    statcd 가 SALE_PROGRS 인 항목만 재고 있음이다. 옵션 단(boxIndex)이 둘 이상이면 unsupported_site 다.
    """
    parser = _SsfOptionParser()
    parser.feed(html)
    if len(parser.box_indexes) > 1:
        return MarketplaceStock(status=SIZE_STATUS_UNSUPPORTED_SITE)
    in_stock: dict[str, bool] = {}
    for option_code, status_code in parser.options:
        size = normalize_size(option_code)
        if size is None:
            continue
        in_stock[size] = in_stock.get(size, True) and status_code == SSF_ON_SALE_STATUS
    if not in_stock:
        return MarketplaceStock(status=SIZE_STATUS_NO_SIZE_OPTIONS)
    return MarketplaceStock(status=SIZE_STATUS_VERIFIED, in_stock=in_stock)


# ---------------------------------------------------------------------------
# 사이트별 읽기
# ---------------------------------------------------------------------------

async def _open_product_page(page, url: str) -> None:
    """상품 페이지로 이동한다. 이동 예외는 본문이 렌더링됐을 수 있어 넘기고, 403/429 는 중단한다."""
    response = None
    try:
        response = await page.goto(url, wait_until="domcontentloaded", timeout=PAGE_LOAD_TIMEOUT_MS)
    except Exception as exc:
        logger.debug("구매처 페이지 goto 에러(읽기 계속): url=%s, error=%s", url, type(exc).__name__)
    check_response(response)
    await page.wait_for_timeout(PAGE_SETTLE_MS)


async def _read_open_list_texts(page, item_selector: str) -> list[str]:
    await page.wait_for_selector(item_selector, state="attached", timeout=OPTION_WAIT_TIMEOUT_MS)
    return await page.locator(item_selector).all_text_contents()


async def _read_naver_stock(page, url: str) -> MarketplaceStock:
    await _open_product_page(page, url)
    # 주소만으로는 같은 주소에 뜨는 캡차·계정 보호 화면을 못 잡아 화면 신호(NaverDiagnostics.check 와 같은 마커)를 함께 본다.
    reason, _ = classify_page_markers(page.url, await page.evaluate(PAGE_MARKERS_JS))
    if reason in NAVER_BLOCKING_REASONS:
        raise CrawlBlockedError(f"네이버 접근 상태 {reason} — 자동 재시도 없이 중단합니다")
    labels = await page.evaluate(_LABELS_JS, [NAVER_SIZE_LABEL, *NAVER_OTHER_OPTION_LABELS])
    if NAVER_SIZE_LABEL not in labels:
        return MarketplaceStock(status=SIZE_STATUS_NO_SIZE_OPTIONS)
    if any(label in NAVER_OTHER_OPTION_LABELS for label in labels):
        return MarketplaceStock(status=SIZE_STATUS_UNSUPPORTED_SITE)
    await page.evaluate(_CLICK_LABEL_JS, NAVER_SIZE_LABEL)
    return stock_from_option_texts(await _read_open_list_texts(page, NAVER_OPTION_ITEM_SELECTOR))


async def _read_musinsa_stock(page, url: str) -> MarketplaceStock:
    await _open_product_page(page, url)
    list_buttons = await page.locator(MUSINSA_OPEN_LIST_SELECTOR).count()
    if list_buttons == 0:
        return MarketplaceStock(status=SIZE_STATUS_NO_SIZE_OPTIONS)
    if list_buttons > 1:
        return MarketplaceStock(status=SIZE_STATUS_UNSUPPORTED_SITE)
    await page.locator(MUSINSA_OPEN_LIST_SELECTOR).first.click()
    return stock_from_option_texts(await _read_open_list_texts(page, MUSINSA_OPTION_ITEM_SELECTOR))


async def _read_ssf_stock(page, url: str) -> MarketplaceStock:
    """SSF SHOP 은 서버 HTML 에 옵션 속성이 있어 브라우저 없이 읽는다. page 는 쓰지 않는다."""
    return parse_ssf_options(await _fetch_html_async(url))


StockReader = Callable[[object, str], Awaitable[MarketplaceStock]]

_STOCK_READERS: dict[str, StockReader] = {
    SITE_NAVER: _read_naver_stock,
    SITE_MUSINSA: _read_musinsa_stock,
    SITE_SSFSHOP: _read_ssf_stock,
}


async def read_marketplace_stock(page, product: MarketplaceProduct) -> MarketplaceStock:
    """구매처 상품의 사이즈별 재고를 읽는다.

    지원하지 않는 사이트는 unsupported_site, 읽기 실패는 marketplace_unreadable 로 돌려준다.
    CrawlBlockedError 는 그대로 올린다.
    """
    reader = _STOCK_READERS.get(marketplace_site(product.url) or "")
    if reader is None:
        return MarketplaceStock(status=SIZE_STATUS_UNSUPPORTED_SITE)
    await pause(config.SITE_DELAY_MIN_SEC, config.SITE_DELAY_MAX_SEC, STOCK_PAUSE_REASON)
    try:
        return await reader(page, product.url)
    except CrawlBlockedError:
        raise
    except Exception as exc:
        logger.warning("구매처 재고 읽기 실패: url=%s, error=%s: %s", product.url, type(exc).__name__, exc)
        return MarketplaceStock(status=SIZE_STATUS_MARKETPLACE_UNREADABLE)
