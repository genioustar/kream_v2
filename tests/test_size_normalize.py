"""사이즈 표기 정규화. 입력 문자열은 2026-12-07 실측 화면 텍스트다."""
import unittest

from common.sizes import ONE_SIZE_KEY, normalize_size


class NormalizeSizeTests(unittest.TestCase):
    def test_kream_and_marketplace_numeric_forms_share_one_key(self):
        for raw in ("W255", "255", "w255", " 255 ", "W255\n500,000", "W255\n구매입찰"):
            with self.subTest(raw=raw):
                self.assertEqual(normalize_size(raw), "255")

    def test_sold_out_and_stock_suffixes_are_ignored(self):
        self.assertEqual(normalize_size("250 (품절)"), "250")
        self.assertEqual(normalize_size("240 4개 남음"), "240")
        self.assertEqual(normalize_size("240\n내일(화) 도착보장\n4개 남음"), "240")

    def test_half_sizes_keep_the_decimal(self):
        self.assertEqual(normalize_size("272.5"), "272.5")
        self.assertEqual(normalize_size("W22.5"), "22.5")

    def test_letter_sizes_are_upper_cased(self):
        for raw, expected in (("M", "M"), ("xl", "XL"), ("XXL (품절)", "XXL"), ("S\n3개 남음", "S"), ("2XL", "2XL")):
            with self.subTest(raw=raw):
                self.assertEqual(normalize_size(raw), expected)

    def test_one_size_variants_collapse_to_one_key(self):
        for raw in ("ONE SIZE", "one size", "ONESIZE", "ONE  SIZE (품절)"):
            with self.subTest(raw=raw):
                self.assertEqual(normalize_size(raw), ONE_SIZE_KEY)

    def test_unreadable_values_are_none(self):
        for raw in (None, "", "   ", "구매입찰", "MEDIUM", "색상", "택배", "5", "1000"):
            with self.subTest(raw=raw):
                self.assertIsNone(normalize_size(raw))


if __name__ == "__main__":
    unittest.main()
