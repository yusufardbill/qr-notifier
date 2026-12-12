import unittest

from qrnotifier import parser


class ParseAmountTest(unittest.TestCase):
    def test_formats(self):
        cases = {
            "Kamu menerima Rp20.137 dari QRIS": 20137,
            "Rp 1.000": 1000,
            "Rp1.000.000,00 masuk": 1000000,
            "Rp5000": 5000,
            "rp25.137": 25137,
        }
        for text, want in cases.items():
            self.assertEqual(parser.parse_amount(text), want, text)

    def test_none(self):
        for text in ("", "Promo cashback hari ini", "Rp20.137,50"):
            self.assertIsNone(parser.parse_amount(text), text)


class RealSampleTest(unittest.TestCase):
    """docs/engineering/dana-notification-samples.md #1"""
    TITLE = "Pembayaran Masuk"
    TEXT = "Rp519 diterima di ShaziaDev, Service."

    def test_sample_1(self):
        self.assertEqual(parser.parse_amount(self.TEXT), 519)
        self.assertEqual(parser.classify(self.TITLE, self.TEXT), parser.INCOMING)

    def test_same_format_thousands(self):
        self.assertEqual(parser.parse_amount("Rp20.137 diterima di ShaziaDev, Service."), 20137)


class ClassifyTest(unittest.TestCase):
    def test_incoming(self):
        self.assertEqual(parser.classify("Dana Masuk", "Rp20.137"), parser.INCOMING)
        self.assertEqual(parser.classify("DANA", "Kamu menerima Rp20.137"), parser.INCOMING)

    def test_unknown_is_conservative(self):
        self.assertEqual(parser.classify("DANA", "Pembayaran Rp20.137 berhasil"), parser.UNKNOWN)
        self.assertEqual(parser.classify("Promo", "Diskon Rp5.000"), parser.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
