"""Parser notifikasi DANA.

Contoh asli (docs/engineering/dana-notification-samples.md #1, DANA Bisnis):
  title "Pembayaran Masuk", text "Rp519 diterima di ShaziaDev, Service."
Baru satu contoh, jadi aturannya tetap konservatif:
- nominal diambil dari teks (format titik ribuan), bukan dari field lain;
- notifikasi hanya dicocokkan otomatis bila teksnya jelas "uang masuk";
- selain itu disimpan sebagai `unknown` dan muncul di daftar unmatched, supaya tidak ada uang yang hilang
  dan tidak ada order yang salah ditandai lunas.
"""
import re

_AMOUNT = re.compile(r"Rp\s?\.?\s?(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?", re.IGNORECASE)
_INCOMING = re.compile(r"\b(menerima|diterima|terima|masuk|received)\b", re.IGNORECASE)

INCOMING = "incoming"
UNKNOWN = "unknown"


def parse_amount(text: str) -> int | None:
    """'Rp20.137' -> 20137. Desimal ',00' diterima; desimal selain nol -> None (bukan nominal unik kita)."""
    m = _AMOUNT.search(text or "")
    if not m:
        return None
    cents = m.group(2)
    if cents and int(cents) != 0:
        return None
    return int(m.group(1).replace(".", ""))


def classify(title: str, text: str) -> str:
    return INCOMING if _INCOMING.search(f"{title} {text}") else UNKNOWN
