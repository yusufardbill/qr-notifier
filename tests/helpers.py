"""QRIS statis buatan untuk test (bukan milik siapa pun)."""
import os
import tempfile

from qrnotifier import qris
from qrnotifier.db import Store


def tlv(tag, value):
    return f"{tag}{len(value):02d}{value}"


def make_static(extra_tip=False):
    merchant = tlv("00", "ID.CO.QRIS.WWW") + tlv("01", "936009150000000001") + tlv("02", "ID1020000000001") + tlv("03", "UMI")
    body = (tlv("00", "01") + tlv("01", "11") + tlv("26", merchant) + tlv("52", "4829") + tlv("53", "360")
            + (tlv("55", "01") if extra_tip else "") + tlv("58", "ID") + tlv("59", "TOKO CONTOH")
            + tlv("60", "JAKARTA") + tlv("61", "12345") + "6304")
    return body + qris.crc16_ccitt_false(body)


STATIC = make_static()


def temp_store():
    d = tempfile.mkdtemp(prefix="qrn-test-")
    return Store(os.path.join(d, "test.db"))
