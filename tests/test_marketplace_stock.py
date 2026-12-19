"""구매처 사이즈 재고 파싱·디스패치. 실측 목록 텍스트와 SSF 서버 HTML 발췌 픽스처를 쓴다."""
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from common import marketplace_stock
from common.marketplace_stock import (
    marketplace_site,
    parse_ssf_options,
    read_marketplace_stock,
    stock_from_option_texts,
)
from common.models import (
    SIZE_STATUS_MARKETPLACE_UNREADABLE,
    SIZE_STATUS_NO_SIZE_OPTIONS,
    SIZE_STATUS_UNSUPPORTED_SITE,
    SIZE_STATUS_VERIFIED,
    MarketplaceProduct,
    MarketplaceStock,
)
from common.pacing import CrawlBlockedError
from naver.diagnostics import PAGE_MARKERS_JS

FIXTURES = Path(__file__).resolve().parent / "fixtures"
NAVER_URL = "https://brand.naver.com/adidas/products/123"
SMARTSTORE_URL = "https://smartstore.naver.com/aint/products/456"
MUSINSA_URL = "https://www.musinsa.com/products/3333"
SSF_URL = "https://www.ssfshop.com/ADIDAS-KOREA/GQDO24040878590/good"


# NaverDiagnostics.check 가 읽는 화면 신호. 평소 상품 페이지는 모두 거짓이다.
BENIGN_MARKERS = {
    "protection_present": False, "login_present": False, "challenge_present": False, "authenticated_present": False,
}


def product(url: str | None) -> MarketplaceProduct:
    return MarketplaceProduct(
        site_name="x", product_name="상품", model_name="AB1234", price=1000, url=url, crawled_at="2026-12-07T00:00:00",
    )


class MarketplaceSiteTests(unittest.TestCase):
    def test_hosts_map_to_sites(self):
        self.assertEqual(marketplace_site(NAVER_URL), "naver")
        self.assertEqual(marketplace_site(SMARTSTORE_URL), "naver")
        self.assertEqual(marketplace_site(MUSINSA_URL), "musinsa")
        self.assertEqual(marketplace_site(SSF_URL), "ssfshop")

    def test_unknown_hosts_and_missing_url_are_none(self):
        for url in ("https://www.nike.com/kr/t/x", "https://www.adidas.co.kr/x", "https://evilnaver.com/x", "", None):
            with self.subTest(url=url):
                self.assertIsNone(marketplace_site(url))


class OptionTextTests(unittest.TestCase):
    def test_naver_list_marks_sold_out_sizes(self):
        stock = stock_from_option_texts(["250 (품절)", "260", "270"])
        self.assertEqual(stock.status, SIZE_STATUS_VERIFIED)
        self.assertEqual(stock.in_stock, {"250": False, "260": True, "270": True})

    def test_musinsa_list_with_remaining_counts(self):
        stock = stock_from_option_texts(["230 (품절)", "240\n내일(화) 도착보장\n4개 남음", "250 ... 2개 남음"])
        self.assertEqual(stock.in_stock, {"230": False, "240": True, "250": True})

    def test_musinsa_sold_out_item_with_restock_link_text(self):
        # 2026-12-07 무신사 실측 항목 텍스트
        stock = stock_from_option_texts(["230 (품절)\n재입고 알림", "240\n내일(화) 도착보장\n4개 남음"])
        self.assertEqual(stock.in_stock, {"230": False, "240": True})

    def test_option_item_selectors_are_per_site(self):
        self.assertEqual(marketplace_stock.NAVER_OPTION_ITEM_SELECTOR, "[role='option'], ul[role='listbox'] > li")
        self.assertIn("static-dropdown-menu", marketplace_stock.MUSINSA_OPTION_ITEM_SELECTOR)
        self.assertIn("SelectOptionItemContainer", marketplace_stock.MUSINSA_OPTION_ITEM_SELECTOR)

    def test_no_readable_size_is_no_size_options(self):
        for texts in ([], ["색상 선택", "택배"]):
            with self.subTest(texts=texts):
                self.assertEqual(stock_from_option_texts(texts).status, SIZE_STATUS_NO_SIZE_OPTIONS)

    def test_duplicate_size_is_in_stock_only_if_all_entries_are(self):
        self.assertEqual(stock_from_option_texts(["250", "250 (품절)"]).in_stock, {"250": False})


class SsfOptionTests(unittest.TestCase):
    def setUp(self):
        self.html = (FIXTURES / "ssf_good_options.html").read_text(encoding="utf-8")

    def test_floating_duplicates_merge_and_only_sale_progress_is_in_stock(self):
        stock = parse_ssf_options(self.html)
        self.assertEqual(stock.status, SIZE_STATUS_VERIFIED)
        self.assertEqual(stock.in_stock, {"220": True, "225": True, "230": False})

    def test_script_template_and_delivery_links_are_not_options(self):
        self.assertEqual(set(parse_ssf_options(self.html).in_stock), {"220", "225", "230"})

    def test_conflicting_duplicate_is_out_of_stock(self):
        html = self.html.replace(
            'id="floatLi_IT1_1" class="select-item" data="IT1" boxIndex="1" dataType="partmal"><a class="select-value" data-value="" godNo="GQDO24040878590" optCd="220" statCd="SALE_PROGRS"',
            'id="floatLi_IT1_1" class="select-item" data="IT1" boxIndex="1" dataType="partmal"><a class="select-value" data-value="" godNo="GQDO24040878590" optCd="220" statCd="TEMP_SOLD_OUT"',
        )
        self.assertFalse(parse_ssf_options(html).in_stock["220"])

    def test_delivery_item_without_box_index_is_not_an_option_box(self):
        # 실제 페이지에서 이 항목 때문에 옵션 단이 둘로 세어 unsupported_site 가 나왔다.
        self.assertIn('id="FLOAT_GNRL_DLV"', self.html)
        stock = parse_ssf_options(self.html)
        self.assertEqual(stock.status, SIZE_STATUS_VERIFIED)
        self.assertNotIn("택배", stock.in_stock)

    def test_two_option_boxes_are_unsupported(self):
        html = self.html.replace('boxIndex="1" dataType="partmal"', 'boxIndex="2" dataType="partmal"', 1)
        self.assertEqual(parse_ssf_options(html).status, SIZE_STATUS_UNSUPPORTED_SITE)

    def test_page_without_options_is_no_size_options(self):
        self.assertEqual(parse_ssf_options("<html><body>없음</body></html>").status, SIZE_STATUS_NO_SIZE_OPTIONS)


class FakeNaverPage:
    def __init__(self, labels, url=NAVER_URL, option_texts=("250 (품절)", "260"), markers=None):
        self.url = url
        self.markers = markers or dict(BENIGN_MARKERS)
        self.labels = labels
        self.option_texts = list(option_texts)
        self.clicked_labels: list[str] = []

    async def goto(self, url, wait_until=None, timeout=None):
        return None

    async def wait_for_timeout(self, timeout):
        return None

    async def evaluate(self, source, arg=None):
        if source == PAGE_MARKERS_JS:
            return dict(self.markers)
        if source == marketplace_stock._LABELS_JS:
            return self.labels
        if source == marketplace_stock._CLICK_LABEL_JS:
            self.clicked_labels.append(arg)
            return True
        raise AssertionError("예상하지 못한 evaluate")

    async def wait_for_selector(self, selector, state=None, timeout=None):
        return None

    def locator(self, selector):
        page = self

        class Items:
            async def all_text_contents(self):
                return page.option_texts

        return Items()


class DispatchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        patcher = patch.object(marketplace_stock, "pause", AsyncMock())
        patcher.start()
        self.addCleanup(patcher.stop)

    async def test_unsupported_sites_and_missing_url(self):
        for url in ("https://www.nike.com/kr/t/x", "https://www.adidas.co.kr/x", None):
            with self.subTest(url=url):
                stock = await read_marketplace_stock(FakeNaverPage([]), product(url))
                self.assertEqual(stock.status, SIZE_STATUS_UNSUPPORTED_SITE)

    async def test_naver_reads_the_size_list(self):
        page = FakeNaverPage(["사이즈"])
        stock = await read_marketplace_stock(page, product(NAVER_URL))
        self.assertEqual(stock.in_stock, {"250": False, "260": True})
        self.assertEqual(page.clicked_labels, ["사이즈"])

    async def test_naver_two_tier_options_are_unsupported(self):
        stock = await read_marketplace_stock(FakeNaverPage(["색상", "사이즈"]), product(NAVER_URL))
        self.assertEqual(stock.status, SIZE_STATUS_UNSUPPORTED_SITE)

    async def test_naver_without_size_button_is_no_size_options(self):
        stock = await read_marketplace_stock(FakeNaverPage([]), product(NAVER_URL))
        self.assertEqual(stock.status, SIZE_STATUS_NO_SIZE_OPTIONS)

    async def test_naver_login_or_protection_page_is_not_swallowed(self):
        for url in ("https://nid.naver.com/nidlogin.login?x=1", "https://nid.naver.com/user2/help/idSafetyRelease"):
            with self.subTest(url=url):
                with self.assertRaises(CrawlBlockedError):
                    await read_marketplace_stock(FakeNaverPage(["사이즈"], url=url), product(NAVER_URL))

    async def test_same_url_protection_login_or_captcha_screens_are_not_swallowed(self):
        # 주소는 상품 페이지 그대로인데 본문에 보호·로그인·캡차 신호가 뜨는 경우
        for signal in ("protection_present", "login_present", "challenge_present"):
            with self.subTest(signal=signal):
                page = FakeNaverPage(["사이즈"], markers={**BENIGN_MARKERS, signal: True})
                with self.assertRaises(CrawlBlockedError):
                    await read_marketplace_stock(page, product(NAVER_URL))
                self.assertEqual(page.clicked_labels, [])

    async def test_logged_in_marker_alone_does_not_block(self):
        page = FakeNaverPage(["사이즈"], markers={**BENIGN_MARKERS, "authenticated_present": True})
        stock = await read_marketplace_stock(page, product(NAVER_URL))
        self.assertEqual(stock.status, SIZE_STATUS_VERIFIED)

    async def test_blocked_http_status_is_not_swallowed(self):
        page = FakeNaverPage(["사이즈"])
        page.goto = AsyncMock(return_value=type("Response", (), {"status": 403})())
        with self.assertRaises(CrawlBlockedError):
            await read_marketplace_stock(page, product(NAVER_URL))

    async def test_reader_failure_is_unreadable(self):
        page = FakeNaverPage(["사이즈"])
        page.wait_for_selector = AsyncMock(side_effect=TimeoutError("timeout"))
        stock = await read_marketplace_stock(page, product(NAVER_URL))
        self.assertEqual(stock.status, SIZE_STATUS_MARKETPLACE_UNREADABLE)

    async def test_ssf_uses_http_html_without_the_page(self):
        html = (FIXTURES / "ssf_good_options.html").read_text(encoding="utf-8")
        with patch.object(marketplace_stock, "_fetch_html_async", AsyncMock(return_value=html)) as fetch:
            stock = await read_marketplace_stock(object(), product(SSF_URL))
        fetch.assert_awaited_once_with(SSF_URL)
        self.assertEqual(stock.in_stock["225"], True)

    async def test_ssf_blocked_is_not_swallowed(self):
        with patch.object(marketplace_stock, "_fetch_html_async", AsyncMock(side_effect=CrawlBlockedError("429"))):
            with self.assertRaises(CrawlBlockedError):
                await read_marketplace_stock(object(), product(SSF_URL))

    async def test_ssf_http_error_is_unreadable(self):
        with patch.object(marketplace_stock, "_fetch_html_async", AsyncMock(side_effect=OSError("down"))):
            stock = await read_marketplace_stock(object(), product(SSF_URL))
        self.assertEqual(stock.status, SIZE_STATUS_MARKETPLACE_UNREADABLE)

    async def test_musinsa_button_count_decides_support(self):
        class MusinsaPage(FakeNaverPage):
            def __init__(self, count):
                super().__init__([], url=MUSINSA_URL)
                self.count = count

            def locator(self, selector):
                page = self

                class Items:
                    first = None

                    async def count(self_inner):
                        return page.count

                    async def click(self_inner):
                        page.clicked_labels.append(selector)

                    async def all_text_contents(self_inner):
                        return page.option_texts

                items = Items()
                items.first = items
                return items

        self.assertEqual((await read_marketplace_stock(MusinsaPage(0), product(MUSINSA_URL))).status, SIZE_STATUS_NO_SIZE_OPTIONS)
        self.assertEqual((await read_marketplace_stock(MusinsaPage(2), product(MUSINSA_URL))).status, SIZE_STATUS_UNSUPPORTED_SITE)
        one = MusinsaPage(1)
        one.wait_for_selector = AsyncMock()
        stock = await read_marketplace_stock(one, product(MUSINSA_URL))
        self.assertEqual(stock, MarketplaceStock(SIZE_STATUS_VERIFIED, {"250": False, "260": True}))
        self.assertIn(marketplace_stock.MUSINSA_OPEN_LIST_SELECTOR, one.clicked_labels)
        self.assertEqual(one.wait_for_selector.await_args.args[0], marketplace_stock.MUSINSA_OPTION_ITEM_SELECTOR)


if __name__ == "__main__":
    unittest.main()
