import unittest

from qrnotifier import qris
from tests.helpers import STATIC, make_static


class CrcTest(unittest.TestCase):
    def test_known_vector(self):
        # Vektor standar CRC-16/CCITT-FALSE
        self.assertEqual(qris.crc16_ccitt_false("123456789"), "29B1")

    def test_static_fixture_valid(self):
        self.assertTrue(qris.has_valid_crc(STATIC))
        qris.validate_static(STATIC)


class DynamicTest(unittest.TestCase):
    def test_converts_to_dynamic_with_amount(self):
        dyn = qris.to_dynamic(STATIC, 20137)
        tags = qris.parse_tlv(dyn)
        d = dict(tags)
        self.assertEqual(d["01"], "12")
        self.assertEqual(d["54"], "20137")
        self.assertTrue(qris.has_valid_crc(dyn))
        self.assertEqual(tags[-1][0], "63")

    def test_tags_stay_ascending_and_others_preserved(self):
        dyn = qris.to_dynamic(STATIC, 1001)
        order = [t for t, _ in qris.parse_tlv(dyn)]
        self.assertEqual(order, sorted(order))
        src = dict(qris.parse_tlv(STATIC))
        out = dict(qris.parse_tlv(dyn))
        for tag in ("00", "26", "52", "53", "58", "59", "60", "61"):
            self.assertEqual(out[tag], src[tag])

    def test_tip_tags_dropped(self):
        dyn = qris.to_dynamic(make_static(extra_tip=True), 5000)
        self.assertNotIn("55", dict(qris.parse_tlv(dyn)))

    def test_existing_amount_replaced(self):
        once = qris.to_dynamic(STATIC, 1500)
        twice = qris.to_dynamic(once, 2500)
        self.assertEqual(dict(qris.parse_tlv(twice))["54"], "2500")
        self.assertEqual([t for t, _ in qris.parse_tlv(twice)].count("54"), 1)

    def test_amount_bounds(self):
        for bad in (999, 0, -1, qris.MAX_AMOUNT + 1, 1000.5, True):
            with self.assertRaises(qris.QrisError):
                qris.to_dynamic(STATIC, bad)
        qris.to_dynamic(STATIC, qris.MAX_AMOUNT)

    def test_rejects_bad_crc(self):
        broken = STATIC[:-4] + ("0000" if STATIC[-4:] != "0000" else "FFFF")
        with self.assertRaises(qris.QrisError):
            qris.to_dynamic(broken, 2000)

    def test_rejects_garbage(self):
        for bad in ("", "hello", "000201" + "zz"):
            with self.assertRaises(qris.QrisError):
                qris.to_dynamic(bad, 2000)


if __name__ == "__main__":
    unittest.main()
