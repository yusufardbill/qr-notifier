"""Bentuk JSON transaksi, kompatibel dengan QRISGate (api-contract.md §2-§4), dan gambar QR."""
import base64
import io
from datetime import datetime, timezone

from .service import order_status


def iso(ms: int | None) -> str | None:
    """Format waktu seperti QRISGate: 2026-10-23T09:15:00.000Z"""
    if ms is None:
        return None
    dt = datetime.fromtimestamp(ms // 1000, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{ms % 1000:03d}Z"


def qr_png_base64(payload: str) -> str:
    """PNG base64 tanpa prefix data URI (nama field QRISGate: qr_image_base64)."""
    import segno  # impor di sini supaya logika inti bisa diuji tanpa segno
    buf = io.BytesIO()
    segno.make(payload, error="m", micro=False).save(buf, kind="png", scale=8, border=4)
    return base64.b64encode(buf.getvalue()).decode()


def transaction_json(row, now_ms: int, with_image: bool = True) -> dict:
    return {
        "transaction_id": row["id"],
        "external_order_id": row["external_ref"],
        "payment_method": "QRIS",
        "base_amount": row["price"],
        "unique_code": row["unique_code"],
        "total_amount": row["amount"],
        "status": order_status(row, now_ms),
        "late": bool(row["late"]),
        "qr_string": row["qris"],
        "qr_image_base64": qr_png_base64(row["qris"]) if with_image else None,
        "bank_transfer": None,
        "checkout_url": None,          # ADR-0004: tidak ada halaman bayar yang dilayani dari HP
        "created_at": iso(row["created_at"]),
        "expires_at": iso(row["expires_at"]),
        "paid_at": iso(row["paid_at"]),
        "paid_source": row["paid_source"],
    }


def callback_json(row) -> dict:
    return {
        "event": "transaction.paid",
        "transaction_id": row["id"],
        "external_order_id": row["external_ref"],
        "payment_method": "QRIS",
        "base_amount": row["price"],
        "unique_code": row["unique_code"],
        "total_amount": row["amount"],
        "status": "PAID",
        "late": bool(row["late"]),
        "paid_at": iso(row["paid_at"]),
        "paid_source": row["paid_source"],
    }
