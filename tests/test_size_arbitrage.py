"""사이즈별 차익 판정: comparator, 부정 캐시, 사이즈 수집 흐름, main 저장."""
import json
import tempfile
import unittest
from dataclasses import asdict
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import config
import main as pipeline
from common.models import (
    SIZE_STATUS_KREAM_LOGGED_OUT,
    SIZE_STATUS_KREAM_SIZES_UNREADABLE,
    SIZE_STATUS_MARKETPLACE_UNREADABLE,
    SIZE_STATUS_NOT_CHECKED,
    SIZE_STATUS_NO_SIZE_OPTIONS,
    SIZE_STATUS_SIZE_UNMATCHED,
    SIZE_STATUS_UNSUPPORTED_SITE,
    SIZE_STATUS_VERIFIED,
    KreamProduct,
    KreamSizeData,
    KreamSizePrice,
    MarketplaceProduct,
    MarketplaceStock,
    SizeArbitrage,
    SizeData,
)
from common.pacing import CrawlBlockedError
from kream import size_flow
from kream.cache import (
    KREAM_CACHE_DIR_NAME,
    REASON_LOW_TRADE,
    REASON_PRICE_GAP,
    KreamCache,
    judge_unprofitable,
    record_unprofitable_models,
)
from kream.comparator import find_arbitrage, size_price_candidates

MIN_GAP = config.MIN_PRICE_DIFF
MIN_TRADE = config.MIN_TRADE_COUNT
BUY_PRICE = 100_000
MODEL = "IG5349"
KREAM_URL = "https://kream.co.kr/products/1"
SHOP_URL = "https://www.musinsa.com/products/10"
TODAY = date(2026, 12, 7)


def shop(url: str | None = SHOP_URL, price: int = BUY_PRICE, model: str = MODEL, site: str = "musinsa") -> MarketplaceProduct:
    return MarketplaceProduct(
        site_name=site, product_name="구매처 상품", model_name=model, price=price, url=url, crawled_at="2026-12-07T00:00:00",
    )


def kream(price: int = BUY_PRICE + MIN_GAP, trade_count: int = MIN_TRADE, url: str = KREAM_URL, model: str = MODEL) -> KreamProduct:
    return KreamProduct(model_name=model, kream_name="Kream 상품", kream_price=price, trade_count=trade_count, kream_url=url)


def size(name: str, price: int | None, trades: int = 5) -> KreamSizePrice:
    return KreamSizePrice(size=name, buy_now_price=price, trade_count_30d=trades)


def verified(*sizes: KreamSizePrice) -> KreamSizeData:
    return KreamSizeData(status=SIZE_STATUS_VERIFIED, sizes=list(sizes))


def data(kream_sizes: KreamSizeData, stock: MarketplaceStock | None = None, *, kream_url: str = KREAM_URL, shop_url: str = SHOP_URL) -> SizeData:
    result = SizeData(kream_sizes={kream_url: kream_sizes})
    if stock is not None:
        result.stock[shop_url] = stock
    return result


def in_stock(**flags: bool) -> MarketplaceStock:
    return MarketplaceStock(status=SIZE_STATUS_VERIFIED, in_stock={name.lstrip("s"): flag for name, flag in flags.items()})


class VerifiedSizeJudgementTests(unittest.TestCase):
    def run_one(self, kream_sizes: KreamSizeData, stock: MarketplaceStock, *, card_price: int = BUY_PRICE + MIN_GAP, trade_count: int = MIN_TRADE):
        return find_arbitrage([shop()], {MODEL: [kream(card_price, trade_count)]}, data(kream_sizes, stock))

    def test_only_in_stock_sizes_with_enough_gap_are_listed_best_first(self):
        kream_sizes = verified(
            size("240", BUY_PRICE + MIN_GAP, 3),        # 재고 있음, 기준선 정확히
            size("250", BUY_PRICE + MIN_GAP * 4, 9),    # 재고 있음, 최대 차익
            size("260", BUY_PRICE + MIN_GAP * 8, 7),    # 차익은 크지만 구매처 품절
            size("270", None, 2),                       # 구매입찰뿐
            size("280", BUY_PRICE + MIN_GAP - 1, 4),    # 차익 미달
            size("290", BUY_PRICE + MIN_GAP * 3, 1),    # 구매처 옵션에 없는 사이즈
        )
        results = self.run_one(kream_sizes, in_stock(s240=True, s250=True, s260=False, s270=True, s280=True))
        self.assertEqual(len(results), 1)
        row = results[0]
        self.assertEqual(row.size_status, SIZE_STATUS_VERIFIED)
        self.assertEqual([(item.size, item.price_diff, item.trade_count) for item in row.sizes],
                         [("250", MIN_GAP * 4, 9), ("240", MIN_GAP, 3)])
        self.assertEqual(row.sizes[0].kream_buy_now_price, BUY_PRICE + MIN_GAP * 4)

    def test_row_values_follow_the_best_size_not_the_cheapest_card_price(self):
        kream_sizes = verified(size("240", BUY_PRICE + MIN_GAP, 3), size("250", BUY_PRICE + MIN_GAP * 4, 9))
        row = self.run_one(kream_sizes, in_stock(s240=True, s250=True), card_price=BUY_PRICE + MIN_GAP)[0]
        self.assertEqual(row.kream_price, BUY_PRICE + MIN_GAP * 4)
        self.assertEqual(row.price_diff, MIN_GAP * 4)
        self.assertEqual(row.trade_count, MIN_TRADE)
        self.assertEqual(row.marketplace_price, BUY_PRICE)

    def test_row_is_dropped_when_no_size_survives(self):
        kream_sizes = verified(size("240", BUY_PRICE + MIN_GAP * 3), size("250", None))
        self.assertEqual(self.run_one(kream_sizes, in_stock(s240=False, s250=True)), [])

    def test_row_is_dropped_when_card_price_would_pass_but_stock_is_empty(self):
        kream_sizes = verified(size("240", BUY_PRICE + MIN_GAP * 2))
        self.assertEqual(self.run_one(kream_sizes, in_stock(s240=False), card_price=BUY_PRICE + MIN_GAP * 2), [])

    def test_row_is_dropped_when_no_size_price_reaches_the_gap_without_any_stock_lookup(self):
        kream_sizes = verified(size("240", BUY_PRICE + MIN_GAP - 1))
        results = find_arbitrage([shop()], {MODEL: [kream()]}, data(kream_sizes))
        self.assertEqual(results, [])

    def test_model_trade_count_filter_still_applies(self):
        kream_sizes = verified(size("240", BUY_PRICE + MIN_GAP * 2))
        self.assertEqual(self.run_one(kream_sizes, in_stock(s240=True), trade_count=MIN_TRADE - 1), [])

    def test_sale_price_is_the_comparison_base(self):
        product = shop()
        product.sale_price = BUY_PRICE - 20_000
        kream_sizes = verified(size("240", BUY_PRICE + MIN_GAP))
        row = find_arbitrage([product], {MODEL: [kream()]}, data(kream_sizes, in_stock(s240=True)))[0]
        self.assertEqual(row.sizes[0].price_diff, MIN_GAP + 20_000)
        self.assertEqual(row.marketplace_price, BUY_PRICE - 20_000)

    def test_size_price_candidates_ignore_stock(self):
        kream_sizes = verified(size("240", BUY_PRICE + MIN_GAP), size("250", None), size("260", BUY_PRICE))
        self.assertEqual([item.size for item in size_price_candidates(BUY_PRICE, kream_sizes)], ["240"])

    def test_rows_are_sorted_by_row_price_diff(self):
        low = shop(url="https://www.musinsa.com/products/11", model="LOW")
        high = shop(url="https://www.musinsa.com/products/12", model="HIGH")
        low_kream = kream(url="https://kream.co.kr/products/2", model="LOW")
        high_kream = kream(url="https://kream.co.kr/products/3", model="HIGH")
        size_data = SizeData(
            kream_sizes={
                low_kream.kream_url: verified(size("240", BUY_PRICE + MIN_GAP)),
                high_kream.kream_url: verified(size("240", BUY_PRICE + MIN_GAP * 5)),
            },
            stock={low.url: in_stock(s240=True), high.url: in_stock(s240=True)},
        )
        results = find_arbitrage([low, high], {"LOW": [low_kream], "HIGH": [high_kream]}, size_data)
        self.assertEqual([row.model_name for row in results], ["HIGH", "LOW"])

    def test_unmatched_size_count_is_summarised_in_one_info_line(self):
        kream_sizes = verified(size("240", BUY_PRICE + MIN_GAP), size("290", BUY_PRICE + MIN_GAP * 2))
        with self.assertLogs("kream.comparator", level="INFO") as captured:
            self.run_one(kream_sizes, in_stock(s240=True))
        lines = [line for line in captured.output if "사이즈 불일치" in line]
        self.assertEqual(len(lines), 1)
        self.assertIn("사이즈 불일치 1개", lines[0])


class SizeUnmatchedTests(unittest.TestCase):
    """Kream 전체 사이즈 키(구매입찰 포함)와 구매처 옵션 키가 하나도 안 겹치면 모델 단위로 표시한다(사용자 결정)."""

    def test_no_candidate_matches_falls_back_to_the_model_level_row(self):
        # 구매처 "95(M)" → "95", Kream "M"
        kream_sizes = verified(size("M", BUY_PRICE + MIN_GAP * 2), size("L", BUY_PRICE + MIN_GAP * 3))
        rows = find_arbitrage([shop()], {MODEL: [kream()]}, data(kream_sizes, in_stock(s95=True, s100=True)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].size_status, SIZE_STATUS_SIZE_UNMATCHED)
        self.assertEqual(rows[0].sizes, [])
        self.assertEqual(rows[0].kream_price, BUY_PRICE + MIN_GAP)
        self.assertEqual(rows[0].price_diff, MIN_GAP)

    def test_same_notation_but_profit_size_outside_the_store_range_is_verified_and_dropped(self):
        # Kream 220~290 중 270 만 판매가가 있고 구매처 옵션은 220~265 뿐이다. 표기는 같으므로 불일치가 아니다.
        names = [str(number) for number in range(220, 295, 5)]
        kream_sizes = verified(*[size(name, BUY_PRICE + MIN_GAP * 2 if name == "270" else None) for name in names])
        stock = MarketplaceStock(status=SIZE_STATUS_VERIFIED, in_stock={str(number): True for number in range(220, 270, 5)})
        self.assertEqual(find_arbitrage([shop()], {MODEL: [kream()]}, data(kream_sizes, stock)), [])

    def test_model_level_filter_still_applies_when_unmatched(self):
        kream_sizes = verified(size("M", BUY_PRICE + MIN_GAP * 2))
        weak = kream(price=BUY_PRICE + MIN_GAP - 1)
        self.assertEqual(find_arbitrage([shop()], {MODEL: [weak]}, data(kream_sizes, in_stock(s95=True))), [])

    def test_partial_match_keeps_the_size_judgement(self):
        kream_sizes = verified(size("240", BUY_PRICE + MIN_GAP * 2), size("M", BUY_PRICE + MIN_GAP * 3))
        rows = find_arbitrage([shop()], {MODEL: [kream()]}, data(kream_sizes, in_stock(s240=True)))
        self.assertEqual([(r.size_status, [s.size for s in r.sizes]) for r in rows], [(SIZE_STATUS_VERIFIED, ["240"])])

    def test_partial_match_with_the_matched_size_out_of_stock_still_drops_the_row(self):
        kream_sizes = verified(size("240", BUY_PRICE + MIN_GAP * 2), size("M", BUY_PRICE + MIN_GAP * 3))
        self.assertEqual(find_arbitrage([shop()], {MODEL: [kream()]}, data(kream_sizes, in_stock(s240=False))), [])


class NonVerifiedStatusTests(unittest.TestCase):
    """검증하지 못한 사유는 모델 단위 판정을 그대로 쓰고 표시만 한다."""

    def legacy(self, size_data: SizeData | None):
        return find_arbitrage([shop()], {MODEL: [kream()]}, size_data)

    def assert_legacy_row_with(self, size_data: SizeData | None, status: str):
        rows = self.legacy(size_data)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].size_status, status)
        self.assertEqual(rows[0].sizes, [])
        self.assertEqual(rows[0].kream_price, BUY_PRICE + MIN_GAP)
        self.assertEqual(rows[0].price_diff, MIN_GAP)

    def test_without_size_data(self):
        self.assert_legacy_row_with(None, SIZE_STATUS_NOT_CHECKED)
        self.assert_legacy_row_with(SizeData(), SIZE_STATUS_NOT_CHECKED)

    def test_kream_side_reasons(self):
        for status in (SIZE_STATUS_KREAM_LOGGED_OUT, SIZE_STATUS_KREAM_SIZES_UNREADABLE):
            with self.subTest(status=status):
                self.assert_legacy_row_with(data(KreamSizeData(status=status)), status)

    def test_marketplace_side_reasons(self):
        verified_sizes = verified(size("240", BUY_PRICE + MIN_GAP * 2))
        for status in (SIZE_STATUS_MARKETPLACE_UNREADABLE, SIZE_STATUS_UNSUPPORTED_SITE, SIZE_STATUS_NO_SIZE_OPTIONS):
            with self.subTest(status=status):
                self.assert_legacy_row_with(data(verified_sizes, MarketplaceStock(status=status)), status)

    def test_verified_sizes_but_stock_never_read_is_not_checked(self):
        self.assert_legacy_row_with(data(verified(size("240", BUY_PRICE + MIN_GAP * 2))), SIZE_STATUS_NOT_CHECKED)

    def test_product_without_url_is_unsupported(self):
        size_data = data(verified(size("240", BUY_PRICE + MIN_GAP * 2)))
        rows = find_arbitrage([shop(url=None)], {MODEL: [kream()]}, size_data)
        self.assertEqual([row.size_status for row in rows], [SIZE_STATUS_UNSUPPORTED_SITE])

    def test_legacy_filter_still_drops_rows_that_fail_the_model_level_gap(self):
        weak = kream(price=BUY_PRICE + MIN_GAP - 1)
        rows = find_arbitrage([shop()], {MODEL: [weak]}, data(KreamSizeData(status=SIZE_STATUS_KREAM_LOGGED_OUT)))
        self.assertEqual(rows, [])


class NegativeCacheJudgementTests(unittest.TestCase):
    def test_gap_is_judged_by_the_most_expensive_size_price(self):
        card = kream(price=BUY_PRICE + MIN_GAP - 1)  # 카드(최저가)만 보면 차익 미달
        sizes = {KREAM_URL: verified(size("240", BUY_PRICE + MIN_GAP - 1), size("260", BUY_PRICE + MIN_GAP * 3))}
        self.assertEqual(judge_unprofitable([card], BUY_PRICE).reason, REASON_PRICE_GAP)
        self.assertIsNone(judge_unprofitable([card], BUY_PRICE, sizes))

    def test_recorded_kream_price_is_the_maximum_size_price(self):
        card = kream(price=BUY_PRICE + 1000)
        sizes = {KREAM_URL: verified(size("240", BUY_PRICE + 1000), size("260", BUY_PRICE + 3000), size("270", None))}
        verdict = judge_unprofitable([card], BUY_PRICE, sizes)
        self.assertEqual(verdict.reason, REASON_PRICE_GAP)
        self.assertEqual(verdict.kream_price, BUY_PRICE + 3000)

    def test_unverified_or_missing_size_data_keeps_the_card_price(self):
        card = kream(price=BUY_PRICE + 1000)
        for sizes in (None, {}, {KREAM_URL: KreamSizeData(status=SIZE_STATUS_KREAM_LOGGED_OUT)}, {KREAM_URL: verified(size("240", None))}):
            with self.subTest(sizes=sizes):
                self.assertEqual(judge_unprofitable([card], BUY_PRICE, sizes).kream_price, BUY_PRICE + 1000)


class LoggedOutNegativeCacheTests(unittest.TestCase):
    """로그아웃 실행일에는 price_gap 을 기록하지 않는다(사용자 결정). low_trade 는 사이즈와 무관해 기록한다."""

    def record(self, products: dict, lowest: int, kream_sizes):
        with tempfile.TemporaryDirectory() as directory:
            cache = KreamCache(Path(directory))
            record_unprofitable_models(cache, products, {name: lowest for name in products}, TODAY, kream_sizes)
            return dict(cache.negative)

    def test_price_gap_is_not_recorded_for_a_logged_out_model(self):
        logged_out = {KREAM_URL: KreamSizeData(status=SIZE_STATUS_KREAM_LOGGED_OUT)}
        gap_kream = kream(price=BUY_PRICE + MIN_GAP - 1)
        self.assertEqual(self.record({MODEL: [gap_kream]}, BUY_PRICE, logged_out), {})
        self.assertEqual(self.record({MODEL: [gap_kream]}, BUY_PRICE, {})[MODEL]["reason"], REASON_PRICE_GAP)

    def test_unreadable_sizes_keep_the_existing_behaviour(self):
        unreadable = {KREAM_URL: KreamSizeData(status=SIZE_STATUS_KREAM_SIZES_UNREADABLE)}
        recorded = self.record({MODEL: [kream(price=BUY_PRICE + MIN_GAP - 1)]}, BUY_PRICE, unreadable)
        self.assertEqual(recorded[MODEL]["reason"], REASON_PRICE_GAP)

    def test_low_trade_is_still_recorded_when_logged_out(self):
        logged_out = {KREAM_URL: KreamSizeData(status=SIZE_STATUS_KREAM_LOGGED_OUT)}
        recorded = self.record({MODEL: [kream(trade_count=MIN_TRADE - 1)]}, BUY_PRICE, logged_out)
        self.assertEqual(recorded[MODEL]["reason"], REASON_LOW_TRADE)

    def test_passing_model_still_clears_its_old_entry_when_logged_out(self):
        logged_out = {KREAM_URL: KreamSizeData(status=SIZE_STATUS_KREAM_LOGGED_OUT)}
        with tempfile.TemporaryDirectory() as directory:
            cache = KreamCache(Path(directory))
            cache.remember_negative(MODEL, REASON_LOW_TRADE, TODAY)
            record_unprofitable_models(cache, {MODEL: [kream()]}, {MODEL: BUY_PRICE}, TODAY, logged_out)
            self.assertNotIn(MODEL, cache.negative)


class SizeFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.context = MagicMock()
        self.context.close_work_page = AsyncMock()
        self.page = object()
        for target, value in (
            ("init_kream_page", AsyncMock(return_value=self.page)),
            ("read_kream_sizes", AsyncMock()),
            ("read_marketplace_stock", AsyncMock(return_value=in_stock(s240=True))),
        ):
            patcher = patch.object(size_flow, target, value)
            setattr(self, target, patcher.start())
            self.addCleanup(patcher.stop)

    async def test_nothing_to_read_does_not_touch_the_browser(self):
        low_trade = {MODEL: [kream(trade_count=MIN_TRADE - 1)]}
        for kream_map, products in ((low_trade, [shop()]), ({MODEL: [kream()]}, [shop(model="OTHER")]), ({}, [shop()])):
            await size_flow.collect_size_data(self.context, kream_map, products, SizeData(), TODAY)
        self.context.close_work_page.assert_not_awaited()
        self.init_kream_page.assert_not_awaited()

    async def test_only_products_with_a_price_passing_size_are_opened(self):
        self.read_kream_sizes.return_value = verified(size("240", BUY_PRICE + MIN_GAP), size("250", BUY_PRICE + MIN_GAP * 9))
        cheap = shop(url="https://www.musinsa.com/products/20", price=BUY_PRICE)
        pricey = shop(url="https://www.musinsa.com/products/21", price=BUY_PRICE + MIN_GAP * 10)
        no_url = shop(url=None)
        size_data = SizeData()
        await size_flow.collect_size_data(self.context, {MODEL: [kream()]}, [cheap, pricey, no_url], size_data, TODAY)
        self.context.close_work_page.assert_awaited_once()
        self.read_kream_sizes.assert_awaited_once_with(self.page, KREAM_URL, TODAY)
        opened = [call.args[1].url for call in self.read_marketplace_stock.await_args_list]
        self.assertEqual(opened, [cheap.url])
        self.assertEqual(set(size_data.stock), {cheap.url})

    async def test_kream_sizes_failure_skips_marketplace_pages(self):
        self.read_kream_sizes.return_value = KreamSizeData(status=SIZE_STATUS_KREAM_SIZES_UNREADABLE)
        size_data = SizeData()
        await size_flow.collect_size_data(self.context, {MODEL: [kream()]}, [shop()], size_data, TODAY)
        self.read_marketplace_stock.assert_not_awaited()
        self.assertEqual(size_data.kream_sizes[KREAM_URL].status, SIZE_STATUS_KREAM_SIZES_UNREADABLE)

    async def test_logout_stops_kream_reads_and_marks_the_rest(self):
        first, second = kream(url="https://kream.co.kr/products/1", model="A"), kream(url="https://kream.co.kr/products/2", model="B")
        done = kream(url="https://kream.co.kr/products/0", model="C")
        self.read_kream_sizes.side_effect = [verified(size("240", BUY_PRICE + MIN_GAP)), size_flow.KreamLoggedOutError("out")]
        size_data = SizeData()
        kream_map = {"C": [done], "A": [first], "B": [second]}
        products = [shop(model="C"), shop(model="A", url="https://www.musinsa.com/products/31"), shop(model="B", url="https://www.musinsa.com/products/32")]
        with self.assertLogs("kream.size_flow", level="WARNING") as captured:
            await size_flow.collect_size_data(self.context, kream_map, products, size_data, TODAY)
        self.assertEqual(self.read_kream_sizes.await_count, 2)
        self.assertEqual(size_data.kream_sizes[done.kream_url].status, SIZE_STATUS_VERIFIED)
        self.assertEqual(size_data.kream_sizes[first.kream_url].status, SIZE_STATUS_KREAM_LOGGED_OUT)
        self.assertEqual(size_data.kream_sizes[second.kream_url].status, SIZE_STATUS_KREAM_LOGGED_OUT)
        self.assertEqual(len(captured.output), 1)

    async def test_blocked_error_propagates_and_keeps_what_was_read(self):
        second = kream(url="https://kream.co.kr/products/2", model="B")
        self.read_kream_sizes.side_effect = [verified(size("240", BUY_PRICE + MIN_GAP)), CrawlBlockedError("429")]
        size_data = SizeData()
        with self.assertRaises(CrawlBlockedError):
            await size_flow.collect_size_data(
                self.context, {MODEL: [kream()], "B": [second]}, [shop(), shop(model="B", url="https://www.musinsa.com/products/40")],
                size_data, TODAY,
            )
        self.assertEqual(list(size_data.kream_sizes), [KREAM_URL])


class MainSizeWiringTests(unittest.IsolatedAsyncioTestCase):
    async def run_main(self, directory: str, fill_size_data, products: list[MarketplaceProduct]):
        async def results(models, context, *, cache):
            for name in models:
                yield name, [kream()]

        async def fake_collect(context, kream_map, marketplace_products, size_data, *args):
            fill_size_data(size_data)

        manager = MagicMock()
        manager.__aenter__ = AsyncMock(return_value=MagicMock())
        manager.__aexit__ = AsyncMock(return_value=False)
        with patch.object(config, "OUTPUT_DIR", directory), \
             patch("main._load_all_products", return_value=products), \
             patch("main.discover_dates", return_value=[]), \
             patch("main.create_browser", return_value=manager), \
             patch("main.iter_kream_results", results), \
             patch("main.collect_size_data", fake_collect):
            await pipeline.main("kream")
        path = Path(directory) / date.today().strftime("%Y%m%d") / "arbitrage_results.json"
        return json.loads(path.read_text(encoding="utf-8"))

    async def test_sizes_and_status_are_saved_as_json(self):
        def fill(size_data: SizeData):
            size_data.kream_sizes[KREAM_URL] = verified(size("240", BUY_PRICE + MIN_GAP * 2, 7), size("250", BUY_PRICE + MIN_GAP * 3, 4))
            size_data.stock[SHOP_URL] = in_stock(s240=True, s250=False)

        with tempfile.TemporaryDirectory() as directory:
            saved = await self.run_main(directory, fill, [shop()])
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["size_status"], SIZE_STATUS_VERIFIED)
        self.assertEqual(saved[0]["sizes"], [asdict(SizeArbitrage("240", BUY_PRICE + MIN_GAP * 2, MIN_GAP * 2, 7))])
        self.assertEqual(saved[0]["kream_price"], BUY_PRICE + MIN_GAP * 2)

    async def test_logged_out_keeps_the_model_level_result(self):
        def fill(size_data: SizeData):
            size_data.kream_sizes[KREAM_URL] = KreamSizeData(status=SIZE_STATUS_KREAM_LOGGED_OUT)

        with tempfile.TemporaryDirectory() as directory:
            saved = await self.run_main(directory, fill, [shop()])
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["size_status"], SIZE_STATUS_KREAM_LOGGED_OUT)
        self.assertEqual(saved[0]["sizes"], [])
        self.assertEqual(saved[0]["kream_price"], BUY_PRICE + MIN_GAP)

    async def test_all_sizes_out_of_stock_removes_the_row(self):
        def fill(size_data: SizeData):
            size_data.kream_sizes[KREAM_URL] = verified(size("240", BUY_PRICE + MIN_GAP * 2))
            size_data.stock[SHOP_URL] = in_stock(s240=False)

        with tempfile.TemporaryDirectory() as directory:
            saved = await self.run_main(directory, fill, [shop()])
        self.assertEqual(saved, [])

    async def test_blocked_during_size_collection_saves_model_level_rows_then_reraises(self):
        def fill(size_data: SizeData):
            size_data.kream_sizes[KREAM_URL] = verified(size("240", BUY_PRICE + MIN_GAP * 2, 3))
            raise CrawlBlockedError("429 during stock")

        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(CrawlBlockedError):
                await self.run_main(directory, fill, [shop()])
            path = Path(directory) / date.today().strftime("%Y%m%d") / "arbitrage_results.json"
            saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual([row["size_status"] for row in saved], [SIZE_STATUS_NOT_CHECKED])
        self.assertEqual(saved[0]["sizes"], [])

    async def test_negative_cache_uses_the_most_expensive_size_not_the_card_price(self):
        def fill(size_data: SizeData):
            # 카드 가격(BUY_PRICE + MIN_GAP)은 차익 기준선인데 구매처 최저가를 올려 카드만으로는 price_gap 이 되게 한다.
            size_data.kream_sizes[KREAM_URL] = verified(size("240", BUY_PRICE + MIN_GAP), size("260", BUY_PRICE + MIN_GAP * 4))
            size_data.stock[SHOP_URL] = in_stock(s240=False, s260=False)

        product = shop(price=BUY_PRICE + 1)
        with tempfile.TemporaryDirectory() as directory:
            saved = await self.run_main(directory, fill, [product])
            cache = KreamCache(Path(directory) / KREAM_CACHE_DIR_NAME)
            cache.load()
        self.assertEqual(saved, [])
        self.assertNotIn(MODEL, cache.negative)


if __name__ == "__main__":
    unittest.main()
