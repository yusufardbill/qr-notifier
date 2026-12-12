"""Aturan bisnis: buat order, terima notifikasi DANA, tandai lunas. Waktu = epoch ms, diberikan pemanggil."""
import hashlib
import json
import random
import secrets
import string
import uuid
from dataclasses import dataclass

from . import parser, qris

TTL_MS = 15 * 60 * 1000          # D4: tampil ke pembeli 15 menit
GRACE_MS = 30 * 60 * 1000        # D4: nominal tetap dicadangkan 30 menit setelah expired
MAX_POST_AGE_MS = 2 * 60 * 60 * 1000
DANA_PACKAGE = "id.dana"
_BASE62 = string.digits + string.ascii_letters


class ApiError(Exception):
    def __init__(self, http: int, code: str, message: str):
        super().__init__(message)
        self.http, self.code, self.message = http, code, message


@dataclass
class NotificationResult:
    outcome: str                 # ignored | duplicate | matched | unmatched
    payment_id: int | None = None
    order_id: str | None = None
    detail: str = ""


def new_order_id() -> str:
    return "trx_" + "".join(secrets.choice(_BASE62) for _ in range(16))


def pick_unique_code(price: int, used_amounts: set[int], rng: random.Random | None = None) -> int | None:
    """Kode 1..999 sehingga price+kode tidak sedang dipakai order lain. Acak supaya tidak bisa ditebak."""
    free = [c for c in range(1, 1000) if price + c not in used_amounts]
    if not free:
        return None
    return (rng or secrets.SystemRandom()).choice(free)


def order_status(row, now_ms: int) -> str:
    if row["status"] == "PAID":
        return "PAID"
    return "PENDING" if now_ms < row["expires_at"] else "EXPIRED"


def validate_create(body) -> tuple[str, int]:
    """Request kompatibel QRISGate: external_order_id, amount (harga dasar), customer_name, payment_method.

    customer_name diterima tapi tidak disimpan (tidak dibutuhkan untuk matching; data pribadi).
    """
    if not isinstance(body, dict):
        raise ApiError(400, "invalid_json", "body harus objek JSON")
    ref = body.get("external_order_id")
    if not isinstance(ref, str) or not (1 <= len(ref.strip()) <= 200):
        raise ApiError(400, "invalid_external_order_id", "external_order_id wajib, 1-200 karakter")
    price = body.get("amount")
    if not isinstance(price, int) or isinstance(price, bool) or not (qris.MIN_PRICE <= price <= qris.MAX_PRICE):
        raise ApiError(400, "invalid_amount", f"amount harus integer {qris.MIN_PRICE}-{qris.MAX_PRICE}")
    method = body.get("payment_method", "QRIS")
    if method != "QRIS":
        raise ApiError(400, "unsupported_payment_method", "hanya payment_method QRIS yang didukung")
    return ref.strip(), price


def create_order(store, static_qris: str, client: str, external_ref: str, price: int, now_ms: int,
                 rng: random.Random | None = None):
    """Return (row, created). Order PENDING dengan external_ref sama dipakai ulang (D12)."""
    with store.tx() as con:
        existing = con.execute(
            "SELECT * FROM orders WHERE client = ? AND external_ref = ? AND status = 'PENDING' AND expires_at > ? "
            "ORDER BY created_at DESC LIMIT 1", (client, external_ref, now_ms)).fetchone()
        if existing:
            if existing["price"] != price:
                raise ApiError(409, "external_order_id_conflict",
                               "external_order_id sudah punya transaksi PENDING dengan amount lain")
            return existing, False

        # Nominal dicadangkan selama reserved_until, termasuk order yang sudah PAID, supaya bayar dobel
        # dengan nominal sama tidak tertaut ke order baru.
        used = {r["amount"] for r in con.execute("SELECT amount FROM orders WHERE reserved_until > ?", (now_ms,))}
        code = pick_unique_code(price, used, rng)
        if code is None:
            raise ApiError(409, "codes_exhausted", "semua kode unik untuk harga ini sedang dipakai, coba lagi nanti")
        amount = price + code
        payload = qris.to_dynamic(static_qris, amount)
        oid = new_order_id()
        con.execute(
            "INSERT INTO orders (id, client, external_ref, price, unique_code, amount, qris, status, created_at, "
            "expires_at, reserved_until) VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, ?, ?)",
            (oid, client, external_ref, price, code, amount, payload, now_ms, now_ms + TTL_MS,
             now_ms + TTL_MS + GRACE_MS))
        return con.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone(), True


def get_order(store, order_id: str, client: str | None = None):
    with store.read() as con:
        row = con.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if row is None or (client is not None and row["client"] != client):
        return None
    return row


def _dedup_key(p: dict, now_ms: int) -> str:
    """Key notifikasi Android + post_time (Relay Bridge selalu mengirim keduanya).

    Tanpa post_time, dua pembayaran asli bernominal sama punya teks identik, jadi hash teks bisa membuang
    pembayaran kedua. Karena itu tanpa post_time tidak ada dedup: retry paling buruk menghasilkan entri
    unmatched ganda yang terlihat owner, bukan uang yang hilang.
    """
    key, post_time = p.get("key"), p.get("post_time")
    if post_time:
        raw = f"{key or ''}|{post_time}|{p.get('title', '')}|{p.get('text', '')}"
        return f"{key}|{post_time}" if key else "sha256:" + hashlib.sha256(raw.encode()).hexdigest()
    return f"nodedup:{now_ms}:{uuid.uuid4()}"


def _event_time(p: dict, now_ms: int) -> int:
    pt = p.get("post_time")
    if isinstance(pt, int) and not isinstance(pt, bool) and 0 <= now_ms - pt <= MAX_POST_AGE_MS:
        return pt
    return now_ms


def _mark_paid(con, order, paid_at: int, source: str, payment_id: int | None, now_ms: int) -> None:
    late = 1 if paid_at >= order["expires_at"] else 0
    con.execute("UPDATE orders SET status = 'PAID', late = ?, paid_source = ?, payment_id = ?, paid_at = ? "
                "WHERE id = ?", (late, source, payment_id, paid_at, order["id"]))
    con.execute("INSERT INTO callbacks (order_id, delivery_id, status, next_attempt_at, updated_at) "
                "VALUES (?, ?, 'pending', ?, ?)", (order["id"], str(uuid.uuid4()), now_ms, now_ms))


def handle_notification(store, payload: dict, now_ms: int, dana_user: str = "0") -> NotificationResult:
    pkg = str(payload.get("pkg", ""))
    user = str(payload.get("user", "0"))
    if pkg != DANA_PACKAGE or user != dana_user:
        return NotificationResult("ignored", detail=f"bukan DANA akun utama ({pkg}@{user})")

    title, text = str(payload.get("title", "")), str(payload.get("text", ""))
    big_text = str(payload.get("big_text", ""))
    amount = None
    for source in (text, big_text, title):
        amount = parser.parse_amount(source)
        if amount is not None:
            break
    kind = parser.classify(title, text or big_text)
    paid_at = _event_time(payload, now_ms)

    with store.tx() as con:
        dedup = _dedup_key(payload, now_ms)
        if con.execute("SELECT 1 FROM payments WHERE dedup_key = ?", (dedup,)).fetchone():
            return NotificationResult("duplicate", detail=dedup)
        cur = con.execute(
            "INSERT INTO payments (dedup_key, amount, kind, raw, paid_at, received_at) VALUES (?, ?, ?, ?, ?, ?)",
            (dedup, amount, kind, json.dumps(payload, ensure_ascii=False, sort_keys=True), paid_at, now_ms))
        pid = cur.lastrowid

        def unmatched(note: str) -> NotificationResult:
            con.execute("UPDATE payments SET note = ? WHERE id = ?", (note, pid))
            return NotificationResult("unmatched", payment_id=pid, detail=note)

        if amount is None and kind != parser.INCOMING:
            # Promo/info DANA ("Peluang menang trip...") tanpa nominal dan tanpa kata uang masuk. Tetap disimpan
            # (raw ada, D7) tapi tidak ditampilkan di list-unmatched / riwayat supaya tidak menenggelamkan
            # pembayaran sungguhan. Teks yang punya "Rp..." tetap unmatched biasa.
            return unmatched("noise")
        if amount is None:
            return unmatched("amount_unparsed")
        if kind != parser.INCOMING:
            return unmatched("not_incoming")
        orders = con.execute(
            "SELECT * FROM orders WHERE amount = ? AND created_at <= ? AND reserved_until > ?",
            (amount, paid_at, paid_at)).fetchall()
        pending = [o for o in orders if o["status"] == "PENDING"]
        if len(pending) == 1:
            _mark_paid(con, pending[0], paid_at, "auto", pid, now_ms)
            con.execute("UPDATE payments SET matched = 1 WHERE id = ?", (pid,))
            return NotificationResult("matched", payment_id=pid, order_id=pending[0]["id"])
        if len(pending) > 1:
            return unmatched("ambiguous")
        if orders:
            return unmatched("already_paid")
        return unmatched("no_order")


def mark_paid_manual(store, order_id: str, now_ms: int, payment_id: int | None = None) -> None:
    """CLI `mark-paid` / `link`: owner yang memutuskan, jadi batas grace tidak diberlakukan."""
    with store.tx() as con:
        order = con.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if order is None:
            raise ApiError(404, "not_found", f"order {order_id} tidak ada")
        if order["status"] == "PAID":
            raise ApiError(409, "already_paid", f"order {order_id} sudah PAID")
        paid_at = now_ms
        if payment_id is not None:
            pay = con.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
            if pay is None:
                raise ApiError(404, "not_found", f"payment {payment_id} tidak ada")
            if pay["matched"]:
                raise ApiError(409, "already_matched", f"payment {payment_id} sudah tertaut ke order lain")
            paid_at = pay["paid_at"]
            con.execute("UPDATE payments SET matched = 1, note = 'manual_link' WHERE id = ?", (payment_id,))
        _mark_paid(con, order, paid_at, "manual", payment_id, now_ms)


def list_unmatched(store, limit: int = 50, include_noise: bool = False):
    sql = "SELECT * FROM payments WHERE matched = 0"
    if not include_noise:
        sql += " AND COALESCE(note, '') != 'noise'"
    with store.read() as con:
        return con.execute(sql + " ORDER BY received_at DESC LIMIT ?", (limit,)).fetchall()


WIB_OFFSET_MS = 7 * 60 * 60 * 1000


def _payment_text(raw: str) -> str:
    try:
        p = json.loads(raw)
    except ValueError:
        return ""
    text = str(p.get("text") or p.get("big_text") or p.get("title") or "")
    return text[:200]


def history(store, now_ms: int, limit: int = 50) -> dict:
    """Ringkasan + riwayat untuk layar monitoring di HP (GET /admin/history). Hanya baca.

    "Hari ini" = sejak 00:00 WIB. Notifikasi `noise` (promo) tidak ikut.
    """
    limit = max(1, min(limit, 200))
    day_start = (now_ms + WIB_OFFSET_MS) // 86_400_000 * 86_400_000 - WIB_OFFSET_MS
    with store.read() as con:
        paid = con.execute("SELECT COUNT(*) n, COALESCE(SUM(amount), 0) total FROM orders "
                           "WHERE status = 'PAID' AND paid_at >= ?", (day_start,)).fetchone()
        pending = con.execute("SELECT COUNT(*) FROM orders WHERE status = 'PENDING' AND expires_at > ?",
                              (now_ms,)).fetchone()[0]
        unmatched = con.execute("SELECT COUNT(*) FROM payments WHERE matched = 0 "
                                "AND COALESCE(note, '') != 'noise'").fetchone()[0]
        orders = con.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        payments = con.execute(
            "SELECT p.*, o.id AS order_id, o.external_ref FROM payments p LEFT JOIN orders o ON o.payment_id = p.id "
            "WHERE COALESCE(p.note, '') != 'noise' ORDER BY p.received_at DESC LIMIT ?", (limit,)).fetchall()
        hb = con.execute("SELECT v FROM state WHERE k = 'last_heartbeat'").fetchone()
    return {
        "now": now_ms,
        "summary": {
            "today_paid_count": paid["n"],
            "today_paid_total": paid["total"],
            "pending_count": pending,
            "unmatched_count": unmatched,
            "last_heartbeat": int(hb[0]) if hb else None,
        },
        "orders": [{
            "transaction_id": o["id"],
            "client": o["client"],
            "external_order_id": o["external_ref"],
            "total_amount": o["amount"],
            "status": order_status(o, now_ms),
            "late": bool(o["late"]),
            "paid_source": o["paid_source"],
            "created_at": o["created_at"],
            "paid_at": o["paid_at"],
        } for o in orders],
        "payments": [{
            "id": p["id"],
            "amount": p["amount"],
            "matched": bool(p["matched"]),
            "note": p["note"],
            "transaction_id": p["order_id"],
            "external_order_id": p["external_ref"],
            "text": _payment_text(p["raw"]),
            "paid_at": p["paid_at"],
        } for p in payments],
    }
