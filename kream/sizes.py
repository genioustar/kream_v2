"""
kream/sizes.py
Kream 상품 페이지에서 사이즈별 즉시구매가와 최근 N일 사이즈별 체결 수를 읽는다.

로그인한 ego lite 프로필이 필요하다. 로그아웃 상태에서는 구매하기가 /login 으로 이동한다.
파싱 함수(parse_*, count_recent_trades)는 문자열만 다루는 순수 함수이고,
read_kream_sizes 만 브라우저를 쓴다. 차단 응답(CrawlBlockedError)은 삼키지 않는다.
"""
import logging
import re
from datetime import date, timedelta

import config
from common.models import (
    SIZE_STATUS_KREAM_SIZES_UNREADABLE,
    SIZE_STATUS_VERIFIED,
    KreamSizeData,
    KreamSizePrice,
)
from common.pacing import CrawlBlockedError, check_response
from common.sizes import normalize_size
from kream.crawler import (
    PAGE_LOAD_TIMEOUT,
    SELECTOR_TIMEOUT,
    _human_wait,
    _is_blocked_page,
    _location_href,
    _raise_if_kream_limited,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 셀렉터·문구 (2026-12-07 ego lite 실측)
# ---------------------------------------------------------------------------
BUY_BUTTON_NAME = "구매하기"
# 상품 페이지에 이 버튼이 2개 있고 1개는 숨겨져 있다(2026-12-07 실측).
TRADE_HISTORY_BUTTON_NAME = "거래 내역 더보기"
# 구매하기 바텀시트의 사이즈 항목. innerText 는 "W255\n500,000" 또는 "W220\n구매입찰".
SIZE_OPTION_SELECTOR = ".select_option_picker"
# 거래 내역 더보기는 바텀시트가 아니라 서랍을 연다(남아 있는 .bottom-sheet__content 는 비어 있다).
# 체결 행은 서랍 안 표의 .body_list(자식 div 3개: 사이즈, 가격, 날짜)다. 판매·구매 입찰 표도 같은 형식이지만 세 번째 칸이 수량이라 날짜 정규식이 거른다.
DRAWER_SELECTOR = ".product-transaction-history-drawer__content"
TRADE_ROW_SELECTOR = ".market_price_table .price_body .body_list"
SHEET_CLOSE_SELECTOR = 'a[aria-label="닫기"]'
BID_ONLY_TEXT = "구매입찰"
LOGIN_PATH_MARKER = "/login"

# 체결 내역 서랍 스크롤: 한 번에 약 50건씩 늘어나고 실측 5번째(227건) 이후 증가가 없었다. 그 두 배를 상한으로 둔다.
MAX_TRADE_SCROLLS = 12
# 클릭·스크롤 뒤 화면이 바뀌길 기다리는 시간(초).
SHEET_WAIT_MIN_SEC = 0.8
SHEET_WAIT_MAX_SEC = 1.5
# 스크롤 뒤 행이 늘지 않았을 때 한 번 더 기다리는 시간(초).
TRADE_RELOAD_RETRY_MIN_SEC = 1.5
TRADE_RELOAD_RETRY_MAX_SEC = 2.5
PAGE_SETTLE_MIN_SEC = 1.0
PAGE_SETTLE_MAX_SEC = 2.0

# 체결 행 날짜는 YY/MM/DD 이고 칸 끝에 온다. "빠른배송\n26/11/04" 처럼 앞에 배송 표시가 붙을 수 있다(2026-12-07 실측, 첫 50행 중 11행).
_TRADE_DATE_RE = re.compile(r"(\d{2})/(\d{2})/(\d{2})\s*$")
_PRICE_LINE_RE = re.compile(r"^([\d,]+)\s*원?$")
TRADE_YEAR_BASE = 2000
TRADE_ROW_CELLS = 3

# 상단 링크 텍스트로 로그인 상태를 본다. 로그인이면 true, 로그아웃이면 false, 둘 다 없으면 null.
_LOGIN_STATE_JS = """() => {
    const labels = [...document.querySelectorAll('a')].map((a) => (a.innerText || '').trim());
    if (labels.includes('로그아웃')) return true;
    if (labels.includes('로그인')) return false;
    return null;
}"""

# 상품 페이지 본문에도 최근 5건이 같은 형식으로 있어 반드시 가장 나중에 열린 서랍 안의 행만 읽는다. 서랍이 없으면 null.
_TRADE_ROWS_JS = """(selectors) => {
    const drawers = [...document.querySelectorAll(selectors.drawer)];
    const drawer = drawers[drawers.length - 1];
    if (!drawer) return null;
    const dateRe = /(\\d{2}\\/\\d{2}\\/\\d{2})\\s*$/;
    const rows = [];
    for (const el of drawer.querySelectorAll(selectors.row)) {
        const kids = [...el.children];
        if (kids.length !== selectors.cells || !kids.every((kid) => kid.tagName === 'DIV')) continue;
        const cells = kids.map((kid) => (kid.innerText || '').trim());
        const traded = dateRe.exec(cells[selectors.cells - 1]);
        if (traded) rows.push([...cells.slice(0, selectors.cells - 1), traded[1]]);
    }
    return rows;
}"""

# 서랍 자손에는 스크롤 영역이 없고 조상(.drawer__content)이 스크롤한다. 자손을 먼저 보고, 없으면 조상 방향으로
# overflow-y 가 auto/scroll 이고 내용이 넘치는 첫 요소를 맨 아래로 내려 다음 체결 내역을 불러온다. 없으면 false.
_SCROLL_DRAWER_JS = """(drawerSelector) => {
    const drawers = [...document.querySelectorAll(drawerSelector)];
    const drawer = drawers[drawers.length - 1];
    if (!drawer) return false;
    const scrolls = (el) => {
        const overflow = getComputedStyle(el).overflowY;
        return (overflow === 'auto' || overflow === 'scroll') && el.scrollHeight > el.clientHeight;
    };
    let scroller = [drawer, ...drawer.querySelectorAll('*')].find(scrolls);
    for (let el = drawer.parentElement; !scroller && el; el = el.parentElement) {
        if (scrolls(el)) scroller = el;
    }
    if (!scroller) return false;
    scroller.scrollTop = scroller.scrollHeight;
    return true;
}"""
_TRADE_ROW_ARG = {"drawer": DRAWER_SELECTOR, "row": TRADE_ROW_SELECTOR, "cells": TRADE_ROW_CELLS}


class KreamLoggedOutError(RuntimeError):
    """Kream 이 로그아웃 상태다. 이번 실행의 사이즈 수집을 멈춘다."""


class KreamSizeReadError(RuntimeError):
    """구매하기 시트나 체결 내역 서랍을 읽지 못했다. 그 상품만 읽기 실패로 표시한다."""


# ---------------------------------------------------------------------------
# 순수 파싱
# ---------------------------------------------------------------------------

def _parse_option_price(lines: list[str]) -> tuple[bool, int | None]:
    """사이즈 항목의 나머지 줄에서 (해석 성공 여부, 즉시구매가)를 읽는다. 구매입찰이면 (True, None)."""
    for line in lines:
        if BID_ONLY_TEXT in line:
            return True, None
        matched = _PRICE_LINE_RE.match(line)
        if matched:
            return True, int(matched.group(1).replace(",", ""))
    return False, None


def _lower_price(first: int | None, second: int | None) -> int | None:
    """두 즉시구매가 중 낮은 쪽. None(구매입찰뿐)은 가격이 있는 쪽에 진다."""
    if first is None or second is None:
        return second if first is None else first
    return min(first, second)


def parse_buy_now_options(texts: list[str]) -> dict[str, int | None] | None:
    """구매하기 시트 항목 텍스트를 {정규화 사이즈: 즉시구매가 또는 None} 로 바꾼다.

    사이즈나 가격 줄을 해석하지 못한 항목이 하나라도 있으면 화면 형식이 바뀐 것으로 보고 None 을 반환한다.
    같은 사이즈가 두 번 나오면 낮은 가격을 남긴다.
    """
    options: dict[str, int | None] = {}
    for text in texts:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines:
            continue
        size = normalize_size(lines[0])
        parsed, price = _parse_option_price(lines[1:])
        if size is None or not parsed:
            return None
        options[size] = _lower_price(options[size], price) if size in options else price
    return options


def parse_trade_date(text: str) -> date | None:
    """체결 행 날짜 "YY/MM/DD" 를 date 로 바꾼다. 형식이 다르거나 없는 날짜면 None."""
    matched = _TRADE_DATE_RE.search(text)
    if matched is None:
        return None
    year, month, day = (int(part) for part in matched.groups())
    try:
        return date(TRADE_YEAR_BASE + year, month, day)
    except ValueError:
        return None


def trade_window_start(today: date, window_days: int) -> date:
    """집계 기간의 첫 날. 정확히 window_days 일 전 날짜도 기간에 포함한다."""
    return today - timedelta(days=window_days)


def count_recent_trades(rows: list[list[str]], today: date, window_days: int) -> dict[str, int]:
    """체결 행 [사이즈, 가격, 날짜] 목록에서 기간 안의 사이즈별 체결 수를 센다.

    사이즈나 날짜를 해석하지 못한 행은 건너뛴다.
    """
    start = trade_window_start(today, window_days)
    counts: dict[str, int] = {}
    for row in rows:
        if len(row) != TRADE_ROW_CELLS:
            continue
        size = normalize_size(row[0])
        traded_on = parse_trade_date(row[2])
        if size is None or traded_on is None or traded_on < start:
            continue
        counts[size] = counts.get(size, 0) + 1
    return counts


def _oldest_trade_date(rows: list[list[str]]) -> date | None:
    dates = [parsed for row in rows if len(row) == TRADE_ROW_CELLS and (parsed := parse_trade_date(row[2]))]
    return min(dates) if dates else None


def build_size_prices(
    buy_now: dict[str, int | None], trade_counts: dict[str, int]
) -> list[KreamSizePrice]:
    """즉시구매가 표와 체결 수 표를 합친다. 체결이 없는 사이즈는 0 이다."""
    return [
        KreamSizePrice(size=size, buy_now_price=price, trade_count_30d=trade_counts.get(size, 0))
        for size, price in buy_now.items()
    ]


# ---------------------------------------------------------------------------
# 브라우저 읽기
# ---------------------------------------------------------------------------

async def _is_logged_out(page) -> bool:
    """상단 링크가 로그인이면 True. 읽지 못하면 판정 불가로 보고 False 다(로그아웃이면 구매하기 뒤 /login 이동이 잡는다)."""
    try:
        return await page.evaluate(_LOGIN_STATE_JS) is False
    except Exception as exc:
        logger.warning("Kream 로그인 상태를 읽지 못해 판정 없이 진행합니다: error=%s", type(exc).__name__)
        return False


async def _raise_if_login_page(page) -> None:
    href = await _location_href(page)
    if href is not None and LOGIN_PATH_MARKER in href:
        raise KreamLoggedOutError("구매하기가 로그인 화면으로 이동했습니다")


async def _read_buy_now_options(page) -> dict[str, int | None]:
    await page.get_by_role("button", name=BUY_BUTTON_NAME).click()
    await _human_wait(SHEET_WAIT_MIN_SEC, SHEET_WAIT_MAX_SEC)
    await _raise_if_login_page(page)
    await page.wait_for_selector(SIZE_OPTION_SELECTOR, state="attached", timeout=SELECTOR_TIMEOUT)
    texts = await page.locator(SIZE_OPTION_SELECTOR).all_text_contents()
    options = parse_buy_now_options(texts)
    if not options:
        raise KreamSizeReadError("구매하기 시트의 사이즈 항목을 해석하지 못했습니다")
    return options


async def _read_trade_rows(page, window_start: date) -> list[list[str]]:
    """체결 내역 서랍을 열어 기간 시작일보다 오래된 행이 보일 때까지 스크롤하며 행을 읽는다."""
    await page.get_by_role("button", name=TRADE_HISTORY_BUTTON_NAME).click()
    await _human_wait(SHEET_WAIT_MIN_SEC, SHEET_WAIT_MAX_SEC)
    rows = await page.evaluate(_TRADE_ROWS_JS, _TRADE_ROW_ARG)
    if not rows:
        raise KreamSizeReadError("체결 내역 서랍에서 행을 읽지 못했습니다")
    for _ in range(MAX_TRADE_SCROLLS):
        oldest = _oldest_trade_date(rows)
        if oldest is not None and oldest < window_start:
            return rows
        if not await page.evaluate(_SCROLL_DRAWER_JS, DRAWER_SELECTOR):
            logger.warning("체결 내역 서랍의 스크롤 영역을 찾지 못했습니다 — 사이즈별 체결 수가 실제보다 적을 수 있습니다")
            return rows
        await _human_wait(SHEET_WAIT_MIN_SEC, SHEET_WAIT_MAX_SEC)
        loaded = await page.evaluate(_TRADE_ROWS_JS, _TRADE_ROW_ARG) or rows
        if len(loaded) <= len(rows):
            # 불러오는 중일 수 있어 짧게 한 번 더 기다린 뒤 판단한다.
            await _human_wait(TRADE_RELOAD_RETRY_MIN_SEC, TRADE_RELOAD_RETRY_MAX_SEC)
            loaded = await page.evaluate(_TRADE_ROWS_JS, _TRADE_ROW_ARG) or rows
        if len(loaded) <= len(rows):
            # 재대기 뒤에도 늘지 않으면 이력의 끝이다. 이력 전체가 기간 안인 상품도 여기로 오므로 경고가 아니다.
            logger.info("체결 내역 끝까지 읽음 — %s건, 전부 최근 %s일 안", len(rows), config.KREAM_SIZE_TRADE_WINDOW_DAYS)
            return rows
        rows = loaded
    logger.warning("체결 내역 스크롤이 상한 %s번에 도달했습니다 — 사이즈별 체결 수가 실제보다 적을 수 있습니다", MAX_TRADE_SCROLLS)
    return rows


async def read_kream_sizes(page, kream_url: str, today: date) -> KreamSizeData:
    """Kream 상품 페이지에서 사이즈별 즉시구매가와 최근 체결 수를 읽는다.

    Raises:
        CrawlBlockedError: HTTP 403/429 또는 차단 문구
        KreamLoggedOutError: 로그아웃 상태
    그 밖의 읽기 실패는 status 가 kream_sizes_unreadable 인 결과로 돌려준다.
    """
    _raise_if_kream_limited(page)
    response = None
    try:
        response = await page.goto(kream_url, wait_until="domcontentloaded", timeout=PAGE_LOAD_TIMEOUT)
    except Exception as exc:
        # 일부 리소스 오류로 navigation 예외가 나도 본문은 렌더링될 수 있다. 아래 확인이 실제 화면을 본다.
        logger.debug("Kream 상품 페이지 goto 에러(읽기 계속): url=%s, error=%s", kream_url, type(exc).__name__)
    check_response(response)
    _raise_if_kream_limited(page)
    if await _is_blocked_page(page):
        raise CrawlBlockedError("Kream 상품 페이지 접근 제한/비정상 응답 — 후속 요청 중단")
    await _human_wait(PAGE_SETTLE_MIN_SEC, PAGE_SETTLE_MAX_SEC)
    if await _is_logged_out(page):
        raise KreamLoggedOutError("Kream 상단에 로그인 링크가 보입니다")

    try:
        buy_now = await _read_buy_now_options(page)
        await page.locator(SHEET_CLOSE_SELECTOR).first.click()
        await _human_wait(SHEET_WAIT_MIN_SEC, SHEET_WAIT_MAX_SEC)
        window_start = trade_window_start(today, config.KREAM_SIZE_TRADE_WINDOW_DAYS)
        rows = await _read_trade_rows(page, window_start)
    except (CrawlBlockedError, KreamLoggedOutError):
        raise
    except Exception as exc:
        logger.warning("Kream 사이즈 읽기 실패: url=%s, error=%s: %s", kream_url, type(exc).__name__, exc)
        return KreamSizeData(status=SIZE_STATUS_KREAM_SIZES_UNREADABLE)

    trade_counts = count_recent_trades(rows, today, config.KREAM_SIZE_TRADE_WINDOW_DAYS)
    return KreamSizeData(status=SIZE_STATUS_VERIFIED, sizes=build_size_prices(buy_now, trade_counts))
