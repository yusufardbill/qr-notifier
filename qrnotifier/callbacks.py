"""Antrean callback transaction.paid ke aplikasi klien, dengan retry tersimpan di SQLite (api-contract.md §4)."""
import json
import logging
import threading
import time
import urllib.error
import urllib.request

from . import signing
from .views import callback_json

log = logging.getLogger("qrnotifier.callbacks")

# Jeda sebelum percobaan ke-2..8 (detik). Total 8 percobaan.
RETRY_DELAYS = [30, 120, 600, 1800, 3600, 3 * 3600, 6 * 3600]
MAX_ATTEMPTS = len(RETRY_DELAYS) + 1
TIMEOUT_S = 10


def http_post(url: str, body: bytes, headers: dict) -> tuple[bool, str]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return 200 <= resp.status < 300, f"HTTP {resp.status}"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}"
    except Exception as e:  # koneksi putus, DNS, timeout: semua dicoba ulang
        return False, f"{type(e).__name__}: {e}"


def build_request(order, delivery_id: str, secret: str, now_s: int) -> tuple[bytes, dict]:
    body = json.dumps(callback_json(order), separators=(",", ":")).encode()
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "qr-notifier/1",
        "X-QRN-Event": "transaction.paid",
        "X-QRN-Delivery": delivery_id,
        "X-QRN-Timestamp": str(now_s),
        "X-QRN-Signature": signing.sign(secret, now_s, body),
    }
    return body, headers


def process_due(store, clients: dict, now_ms: int, post=http_post) -> int:
    """Kirim semua callback yang jatuh tempo. Return jumlah yang diproses."""
    with store.read() as con:
        due = con.execute(
            "SELECT c.id AS cb_id, c.delivery_id, c.attempts, o.* FROM callbacks c JOIN orders o ON o.id = c.order_id "
            "WHERE c.status = 'pending' AND c.next_attempt_at <= ? ORDER BY c.next_attempt_at LIMIT 20",
            (now_ms,)).fetchall()
    for row in due:
        client = clients.get(row["client"])
        attempts = row["attempts"] + 1
        if client is None or not client.callback_url:
            ok, info = False, "aplikasi klien tidak punya callback_url"
            attempts = MAX_ATTEMPTS  # tidak ada gunanya diulang
        else:
            body, headers = build_request(row, row["delivery_id"], client.hmac_secret, now_ms // 1000)
            ok, info = post(client.callback_url, body, headers)
        if ok:
            status, next_at = "sent", now_ms
        elif attempts >= MAX_ATTEMPTS:
            status, next_at = "failed", now_ms
        else:
            status, next_at = "pending", now_ms + RETRY_DELAYS[attempts - 1] * 1000
        with store.tx() as con:
            con.execute("UPDATE callbacks SET status = ?, attempts = ?, next_attempt_at = ?, last_error = ?, "
                        "updated_at = ? WHERE id = ?",
                        (status, attempts, next_at, None if ok else info, now_ms, row["cb_id"]))
        log.info("callback order=%s attempt=%d -> %s (%s)", row["id"], attempts, status, info)
    return len(due)


def resend(store, order_id: str, now_ms: int) -> None:
    """CLI `resend-callback`: jadwalkan ulang callback untuk order PAID (delivery_id baru)."""
    import uuid
    with store.tx() as con:
        order = con.execute("SELECT status FROM orders WHERE id = ?", (order_id,)).fetchone()
        if order is None or order["status"] != "PAID":
            raise ValueError(f"order {order_id} tidak ada atau belum PAID")
        con.execute("INSERT INTO callbacks (order_id, delivery_id, status, next_attempt_at, updated_at) "
                    "VALUES (?, ?, 'pending', ?, ?)", (order_id, str(uuid.uuid4()), now_ms, now_ms))


def run_worker(store, clients: dict, stop: threading.Event, interval_s: float = 2.0) -> None:
    while not stop.is_set():
        try:
            process_due(store, clients, int(time.time() * 1000))
        except Exception:
            log.exception("worker callback error")
        stop.wait(interval_s)
