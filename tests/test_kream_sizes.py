"""Kream 사이즈 시세 파싱과 페이지 읽기. 브라우저 없이 실측 문자열과 가짜 페이지로 확인한다."""
import logging
import unittest
from datetime import date
from unittest.mock import AsyncMock, patch

import config
from common.models import SIZE_STATUS_KREAM_SIZES_UNREADABLE, SIZE_STATUS_VERIFIED
from common.pacing import CrawlBlockedError
from kream import sizes as kream_sizes
from kream.sizes import (
    KreamLoggedOutError,
    build_size_prices,
    count_recent_trades,
    parse_buy_now_options,
    parse_trade_date,
    read_kream_sizes,
    trade_window_start,
)

TODAY = date(2026, 12, 7)
WINDOW_DAYS = 30
# 2026-12-07 기준 정확히 30일 전. 기간에 포함하기로 정한 경계다.
BOUNDARY_ROW_DATE = "26/11/07"
JUST_OUTSIDE_ROW_DATE = "26/11/06"
PRODUCT_URL = "https://kream.co.kr/products/184932"

# 상품 184932 구매하기 시트 실측(15개). 실측에 없는 가운데 사이즈 가격은 구매입찰로 채웠다.
BUY_SHEET_TEXTS = [
    "W220\n구매입찰", "W225\n514,000", "W230\n500,000", "W235\n구매입찰", "W240\n구매입찰",
    "W245\n구매입찰", "W250\n구매입찰", "W255\n500,000", "W260\n324,000", "W265\n329,000",
    "W270\n272,000", "W275\n구매입찰", "W280\n구매입찰", "W285\n구매입찰", "W290\n구매입찰",
]


def trade_row(size: str, day: str, price: str = "158,000원") -> list[str]:
    return [size, price, day]


class ParseBuyNowOptionsTests(unittest.TestCase):
    def test_measured_sheet_maps_bid_only_sizes_to_none(self):
        options = parse_buy_now_options(BUY_SHEET_TEXTS)
        self.assertEqual(len(options), 15)
        self.assertIsNone(options["220"])
        self.assertEqual(options["225"], 514000)
        self.assertEqual(options["255"], 500000)
        self.assertEqual(options["270"], 272000)
        self.assertIsNone(options["290"])
        self.assertEqual(min(price for price in options.values() if price is not None), 272000)

    def test_price_with_won_suffix_is_accepted(self):
        self.assertEqual(parse_buy_now_options(["270\n272,000원"]), {"270": 272000})

    def test_unparseable_item_makes_the_whole_sheet_unreadable(self):
        self.assertIsNone(parse_buy_now_options(["W220\n구매입찰", "W225\n품절"]))
        self.assertIsNone(parse_buy_now_options(["???\n500,000"]))

    def test_duplicate_size_keeps_the_lower_price(self):
        self.assertEqual(parse_buy_now_options(["270\n300,000", "W270\n272,000", "270\n구매입찰"]), {"270": 272000})

    def test_one_size_item_is_one_entry(self):
        self.assertEqual(parse_buy_now_options(["ONE SIZE\n50,000"]), {"ONE SIZE": 50000})

    def test_empty_input_is_an_empty_mapping(self):
        self.assertEqual(parse_buy_now_options([]), {})


class CountRecentTradesTests(unittest.TestCase):
    def test_exactly_thirty_days_ago_is_included_and_one_more_day_is_not(self):
        self.assertEqual(trade_window_start(TODAY, WINDOW_DAYS), date(2026, 11, 7))
        rows = [
            trade_row("W245", "26/12/05"),
            trade_row("W245", BOUNDARY_ROW_DATE),
            trade_row("W245", JUST_OUTSIDE_ROW_DATE),
        ]
        self.assertEqual(count_recent_trades(rows, TODAY, WINDOW_DAYS), {"245": 2})

    def test_counts_are_split_by_normalized_size(self):
        rows = [trade_row("W245", "26/12/05"), trade_row("245", "26/12/04"), trade_row("W250", "26/12/04")]
        self.assertEqual(count_recent_trades(rows, TODAY, WINDOW_DAYS), {"245": 2, "250": 1})

    def test_unreadable_rows_are_skipped(self):
        rows = [trade_row("???", "26/12/05"), trade_row("W245", "2026-12-05"), ["W245", "158,000원"], trade_row("W245", "26/13/40")]
        self.assertEqual(count_recent_trades(rows, TODAY, WINDOW_DAYS), {})

    def test_window_uses_the_config_constant(self):
        self.assertEqual(config.KREAM_SIZE_TRADE_WINDOW_DAYS, WINDOW_DAYS)

    def test_fast_delivery_rows_are_counted(self):
        # 2026-12-07 실측: 날짜 칸이 "빠른배송\n26/11/04" 형태인 행이 첫 50행 중 11개였다.
        rows = [trade_row("W245", "빠른배송\n26/12/01"), trade_row("W245", "26/12/01"), trade_row("W245", "빠른배송\n" + JUST_OUTSIDE_ROW_DATE)]
        self.assertEqual(parse_trade_date("빠른배송\n26/11/30"), date(2026, 11, 30))
        self.assertEqual(count_recent_trades(rows, TODAY, WINDOW_DAYS), {"245": 2})

    def test_trade_date_parses_two_digit_year(self):
        self.assertEqual(parse_trade_date("26/12/05"), date(2026, 12, 5))
        self.assertIsNone(parse_trade_date("12/05"))

    def test_sizes_without_trades_get_zero(self):
        prices = build_size_prices({"245": 100000, "250": None}, {"245": 3})
        self.assertEqual([(p.size, p.buy_now_price, p.trade_count_30d) for p in prices], [("245", 100000, 3), ("250", None, 0)])


class FakeLocator:
    def __init__(self, page, selector):
        self.page = page
        self.selector = selector

    @property
    def first(self):
        return self

    async def click(self):
        self.page.clicks.append(self.selector)
        if self.selector == kream_sizes.SHEET_CLOSE_SELECTOR and self.page.fail_close:
            raise RuntimeError("close failed")

    async def all_text_contents(self):
        return self.page.option_texts


class FakeRoleLocator:
    def __init__(self, page, name):
        self.page = page
        self.name = name

    async def click(self):
        self.page.clicks.append(self.name)
        if self.name == kream_sizes.BUY_BUTTON_NAME and self.page.logged_out_on_buy:
            self.page.href = "https://kream.co.kr/login"


class FakePage:
    """사이즈 읽기에 필요한 최소 동작만 흉내 낸다. rows_batches 는 스크롤 때마다 한 칸씩 늘어나는 체결 행 목록이다."""

    def __init__(self, *, option_texts=None, rows_batches=None, logged_in=True, logged_out_on_buy=False, fail_close=False):
        self.option_texts = BUY_SHEET_TEXTS if option_texts is None else option_texts
        self.rows_batches = rows_batches if rows_batches is not None else [[trade_row("W245", "26/12/05")]]
        self.logged_in = logged_in
        self.logged_out_on_buy = logged_out_on_buy
        self.fail_close = fail_close
        self.href = PRODUCT_URL
        self.url = PRODUCT_URL
        self.clicks: list[str] = []
        self.scrolls = 0
        self.sheet_selectors_seen: list[str] = []
        self._kream_blocked_status = None

    async def goto(self, url, wait_until=None, timeout=None):
        return None

    async def content(self):
        return "x" * 600

    def get_by_role(self, role, name=None):
        return FakeRoleLocator(self, name)

    def locator(self, selector):
        return FakeLocator(self, selector)

    async def wait_for_selector(self, selector, state=None, timeout=None):
        return None

    async def evaluate(self, source, arg=None):
        if source == "location.href":
            return self.href
        if source == kream_sizes._LOGIN_STATE_JS:
            return self.logged_in
        if source == kream_sizes._TRADE_ROWS_JS:
            self.sheet_selectors_seen.append(arg)
            return self.rows_batches[min(self.scrolls, len(self.rows_batches) - 1)]
        if source == kream_sizes._SCROLL_DRAWER_JS:
            self.sheet_selectors_seen.append(arg)
            self.scrolls += 1
            return True
        raise AssertionError("예상하지 못한 evaluate: %s" % source[:40])


class ReadKreamSizesTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        patcher = patch.object(kream_sizes, "_human_wait", AsyncMock())
        patcher.start()
        self.addCleanup(patcher.stop)

    async def test_verified_result_combines_prices_and_trade_counts(self):
        page = FakePage(rows_batches=[[
            trade_row("W270", "26/12/05"), trade_row("W270", "26/12/01"), trade_row("W260", "26/11/01"),
        ]])
        data = await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(data.status, SIZE_STATUS_VERIFIED)
        by_size = {item.size: item for item in data.sizes}
        self.assertEqual(by_size["270"].buy_now_price, 272000)
        self.assertEqual(by_size["270"].trade_count_30d, 2)
        self.assertEqual(by_size["260"].trade_count_30d, 0)
        self.assertIsNone(by_size["220"].buy_now_price)
        self.assertEqual(page.clicks, [
            kream_sizes.BUY_BUTTON_NAME, kream_sizes.SHEET_CLOSE_SELECTOR, kream_sizes.TRADE_HISTORY_BUTTON_NAME,
        ])

    async def test_rows_are_read_only_from_the_drawer(self):
        page = FakePage()
        await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(
            {str(seen) for seen in page.sheet_selectors_seen},
            {str(kream_sizes._TRADE_ROW_ARG), kream_sizes.DRAWER_SELECTOR},
        )
        self.assertEqual(kream_sizes.DRAWER_SELECTOR, ".product-transaction-history-drawer__content")
        self.assertEqual(kream_sizes.TRADE_ROW_SELECTOR, ".market_price_table .price_body .body_list")
        self.assertIn("drawer.querySelectorAll(selectors.row)", kream_sizes._TRADE_ROWS_JS)
        self.assertNotIn("document.querySelectorAll(selectors.row)", kream_sizes._TRADE_ROWS_JS)
        self.assertNotIn("bottom-sheet", kream_sizes._TRADE_ROWS_JS + kream_sizes._SCROLL_DRAWER_JS)

    def test_scroll_js_falls_back_from_drawer_descendants_to_ancestors(self):
        js = kream_sizes._SCROLL_DRAWER_JS
        self.assertIn("drawer.querySelectorAll('*')", js)
        self.assertIn("drawer.parentElement", js)
        self.assertLess(js.index("drawer.querySelectorAll('*')"), js.index("drawer.parentElement"))

    async def test_scrolls_until_an_older_row_than_the_window_appears(self):
        recent = [trade_row("W245", "26/12/05")] * 3
        batches = [recent, recent * 2, recent * 2 + [trade_row("W245", JUST_OUTSIDE_ROW_DATE)], recent * 9]
        page = FakePage(rows_batches=batches)
        data = await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(page.scrolls, 2)
        self.assertEqual({item.size: item.trade_count_30d for item in data.sizes}["245"], 6)

    async def test_scroll_stop_uses_the_date_of_fast_delivery_rows(self):
        newest = [trade_row("W245", "빠른배송\n26/12/05")] * 3
        batches = [newest, newest + [trade_row("W245", "빠른배송\n" + JUST_OUTSIDE_ROW_DATE)], newest * 9]
        page = FakePage(rows_batches=batches)
        await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(page.scrolls, 1)

    def test_row_js_accepts_a_date_at_the_end_of_the_cell_and_gets_the_cell_count_from_python(self):
        self.assertIn("const dateRe = /(", kream_sizes._TRADE_ROWS_JS)
        self.assertNotIn("dateRe = /^", kream_sizes._TRADE_ROWS_JS)
        self.assertIn("\\s*$", kream_sizes._TRADE_ROWS_JS)
        self.assertNotIn("!== 3", kream_sizes._TRADE_ROWS_JS)
        self.assertEqual(kream_sizes._TRADE_ROW_ARG["cells"], kream_sizes.TRADE_ROW_CELLS)

    async def test_login_state_read_failure_does_not_stop_the_run(self):
        page = FakePage()
        real_evaluate = page.evaluate

        async def evaluate(source, arg=None):
            if source == kream_sizes._LOGIN_STATE_JS:
                raise RuntimeError("evaluate failed")
            return await real_evaluate(source, arg)

        page.evaluate = evaluate
        data = await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(data.status, SIZE_STATUS_VERIFIED)

    async def test_login_redirect_after_unreadable_login_state_is_still_logged_out(self):
        page = FakePage(logged_out_on_buy=True)
        real_evaluate = page.evaluate

        async def evaluate(source, arg=None):
            if source == kream_sizes._LOGIN_STATE_JS:
                raise RuntimeError("evaluate failed")
            return await real_evaluate(source, arg)

        page.evaluate = evaluate
        with self.assertRaises(KreamLoggedOutError):
            await read_kream_sizes(page, PRODUCT_URL, TODAY)

    async def test_missing_scroller_and_stalled_rows_warn(self):
        class NoScrollerPage(FakePage):
            async def evaluate(self, source, arg=None):
                if source == kream_sizes._SCROLL_DRAWER_JS:
                    return False
                return await super().evaluate(source, arg)

        with self.assertLogs("kream.sizes", level=logging.WARNING) as captured:
            await read_kream_sizes(NoScrollerPage(), PRODUCT_URL, TODAY)
        self.assertTrue(any("스크롤 영역" in line for line in captured.output))
        rows = [trade_row("W245", "26/12/05")] * 4
        # 이력 전체가 기간 안이라 끝까지 읽은 경우는 경고가 아니라 INFO 다.
        with self.assertLogs("kream.sizes", level=logging.INFO) as captured:
            await read_kream_sizes(FakePage(rows_batches=[rows, rows]), PRODUCT_URL, TODAY)
        self.assertFalse(any(line.startswith("WARNING") for line in captured.output))
        self.assertTrue(any(line.startswith("INFO") and "끝까지 읽음" in line for line in captured.output))

    async def test_stops_when_scrolling_adds_nothing(self):
        rows = [trade_row("W245", "26/12/05")] * 4
        page = FakePage(rows_batches=[rows, rows, rows])
        await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(page.scrolls, 1)

    async def test_scroll_cap_stops_and_warns(self):
        batches = [[trade_row("W245", "26/12/05")] * (index + 1) for index in range(kream_sizes.MAX_TRADE_SCROLLS + 5)]
        page = FakePage(rows_batches=batches)
        with self.assertLogs("kream.sizes", level=logging.WARNING) as captured:
            await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(page.scrolls, kream_sizes.MAX_TRADE_SCROLLS)
        self.assertTrue(any("상한" in line for line in captured.output))

    async def test_logged_out_top_link_raises_before_any_click(self):
        page = FakePage(logged_in=False)
        with self.assertRaises(KreamLoggedOutError):
            await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(page.clicks, [])

    async def test_buy_button_redirecting_to_login_raises_logged_out(self):
        page = FakePage(logged_out_on_buy=True)
        with self.assertRaises(KreamLoggedOutError):
            await read_kream_sizes(page, PRODUCT_URL, TODAY)

    async def test_blocked_response_is_not_swallowed(self):
        page = FakePage()
        page.goto = AsyncMock(return_value=type("Response", (), {"status": 429})())
        with self.assertRaises(CrawlBlockedError):
            await read_kream_sizes(page, PRODUCT_URL, TODAY)

    async def test_blocked_text_is_not_swallowed(self):
        page = FakePage()
        page.content = AsyncMock(return_value="잠시 후 다시 시도해 주세요" + "x" * 600)
        with self.assertRaises(CrawlBlockedError):
            await read_kream_sizes(page, PRODUCT_URL, TODAY)

    async def test_unparseable_sheet_is_unreadable_not_an_error(self):
        page = FakePage(option_texts=["W220\n품절"])
        data = await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(data.status, SIZE_STATUS_KREAM_SIZES_UNREADABLE)
        self.assertEqual(data.sizes, [])

    async def test_missing_trade_rows_are_unreadable(self):
        page = FakePage(rows_batches=[[]])
        data = await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(data.status, SIZE_STATUS_KREAM_SIZES_UNREADABLE)

    async def test_close_failure_is_unreadable(self):
        page = FakePage(fail_close=True)
        data = await read_kream_sizes(page, PRODUCT_URL, TODAY)
        self.assertEqual(data.status, SIZE_STATUS_KREAM_SIZES_UNREADABLE)


if __name__ == "__main__":
    unittest.main()
