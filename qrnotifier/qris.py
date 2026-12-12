"""QRIS (EMVCo MPM): parse TLV, CRC16-CCITT-FALSE, dan konversi QRIS statis ke dinamis.

Logika murni tanpa I/O.
"""

MIN_PRICE = 1_000
MAX_PRICE = 9_999_000
MAX_AMOUNT = MAX_PRICE + 999

# Tag 55-57 = indikator tip / convenience fee. Dibuang saat konversi, karena kalau pembayar bisa menambah tip,
# nominal yang masuk tidak lagi sama dengan nominal unik dan matching gagal. (Hal terbuka di architecture §9.)
_DROP_TAGS = {"54", "55", "56", "57", "63"}


class QrisError(ValueError):
    pass


def crc16_ccitt_false(data: str) -> str:
    """CRC16-CCITT-FALSE (poly 0x1021, init 0xFFFF), 4 hex huruf besar."""
    crc = 0xFFFF
    for byte in data.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return f"{crc:04X}"


def parse_tlv(payload: str) -> list[tuple[str, str]]:
    items = []
    i = 0
    while i < len(payload):
        if i + 4 > len(payload):
            raise QrisError(f"TLV terpotong di posisi {i}")
        tag, length = payload[i:i + 2], payload[i + 2:i + 4]
        if not (tag.isdigit() and length.isdigit()):
            raise QrisError(f"tag/panjang bukan angka di posisi {i}")
        n = int(length)
        value = payload[i + 4:i + 4 + n]
        if len(value) != n:
            raise QrisError(f"nilai tag {tag} terpotong")
        items.append((tag, value))
        i += 4 + n
    return items


def _tlv(tag: str, value: str) -> str:
    if len(value) > 99:
        raise QrisError(f"nilai tag {tag} terlalu panjang")
    return f"{tag}{len(value):02d}{value}"


def has_valid_crc(payload: str) -> bool:
    if len(payload) < 8 or payload[-8:-4] != "6304":
        return False
    return crc16_ccitt_false(payload[:-4]) == payload[-4:].upper()


def validate_static(payload: str) -> None:
    payload = payload.strip()
    if not payload.startswith("000201"):
        raise QrisError("QRIS harus diawali 000201")
    if not has_valid_crc(payload):
        raise QrisError("CRC QRIS statis tidak valid")
    tags = dict(parse_tlv(payload))
    if "58" not in tags or "59" not in tags:
        raise QrisError("QRIS tidak punya negara (58) / nama merchant (59)")


def to_dynamic(static_payload: str, amount: int) -> str:
    """QRIS statis -> dinamis dengan nominal tetap. Tag 01 jadi '12', tag 54 = nominal, CRC dihitung ulang."""
    if not isinstance(amount, int) or isinstance(amount, bool) or not (MIN_PRICE <= amount <= MAX_AMOUNT):
        raise QrisError(f"nominal di luar batas: {amount}")
    static_payload = static_payload.strip()
    validate_static(static_payload)

    out = []
    inserted = False
    for tag, value in parse_tlv(static_payload):
        if tag in _DROP_TAGS:
            continue
        if tag == "01":
            value = "12"
        # Tag harus urut naik: sisipkan 54 sebelum tag pertama yang lebih besar dari 54.
        if not inserted and tag > "54":
            out.append(_tlv("54", str(amount)))
            inserted = True
        out.append(_tlv(tag, value))
    if not inserted:
        out.append(_tlv("54", str(amount)))
    body = "".join(out) + "6304"
    return body + crc16_ccitt_false(body)
