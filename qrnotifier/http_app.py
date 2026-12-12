"""Server HTTP di 127.0.0.1. Semua request (termasuk dari internet via cloudflared) datang dari localhost,
jadi asal localhost TIDAK PERNAH dipakai sebagai otorisasi (architecture.md §3)."""
import hmac
import json
import logging
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from . import service, signing
from .views import transaction_json

log = logging.getLogger("qrnotifier.http")
MAX_BODY = 16 * 1024
TX_PATH = "/api/v1/transactions"
_TX_ID_PATH = re.compile(r"^/api/v1/transactions/(trx_[0-9A-Za-z]{16})$")


def now_ms() -> int:
    return int(time.time() * 1000)


class App:
    def __init__(self, config, store, clock=now_ms):
        self.config, self.store, self.clock = config, store, clock

    def client_for(self, auth_header: str | None):
        if not auth_header or not auth_header.startswith("Bearer "):
            return None
        digest = signing.sha256_hex(auth_header[7:].strip())
        found = None
        for c in self.config.clients.values():  # bandingkan semua, constant-time per item
            if hmac.compare_digest(digest, c.api_key_sha256):
                found = c
        return found

    def listener_ok(self, auth_header: str | None) -> bool:
        expected = "Bearer " + self.config.listener_token
        return bool(auth_header) and hmac.compare_digest(auth_header.encode(), expected.encode())


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "qr-notifier"
        sys_version = ""

        def log_message(self, fmt, *args):
            ip = self.headers.get("CF-Connecting-IP", "local") if self.headers else "-"
            log.info("%s %s", ip, fmt % args)

        def send_json(self, status: int, data: dict):
            body = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def error(self, status: int, code: str, message: str):
            self.send_json(status, {"success": False, "error": {"code": code, "message": message}})

        def ok(self, status: int, data: dict):
            self.send_json(status, {"success": True, "data": data})

        def read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise service.ApiError(413, "too_large", "body terlalu besar")
            raw = self.rfile.read(length) if length else b""
            try:
                return json.loads(raw or b"null")
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise service.ApiError(400, "invalid_json", "body bukan JSON valid") from None

        def dispatch(self, method: str):
            path = self.path.split("?", 1)[0]
            try:
                if method == "GET" and path == "/healthz":
                    ok = app.store.ping()
                    return self.send_json(200 if ok else 503, {"ok": ok})
                if path == TX_PATH and method == "POST":
                    return self.create_order()
                m = _TX_ID_PATH.match(path)
                if m and method == "GET":
                    return self.get_order(m.group(1))
                if path == "/webhook" and method == "POST":
                    return self.webhook()
                if path == "/heartbeat" and method == "POST":
                    return self.heartbeat()
                if path == "/admin/history" and method == "GET":
                    return self.admin_history()
                return self.error(404, "not_found", "tidak ada")
            except service.ApiError as e:
                return self.error(e.http, e.code, e.message)
            except Exception:
                log.exception("error %s %s", method, path)
                return self.error(500, "internal", "kesalahan server")

        def require_client(self):
            client = app.client_for(self.headers.get("Authorization"))
            if client is None:
                raise service.ApiError(401, "unauthorized", "API key salah atau tidak ada")
            return client

        def create_order(self):
            client = self.require_client()
            ref, price = service.validate_create(self.read_json())
            now = app.clock()
            row, created = service.create_order(app.store, app.config.qris_static, client.name, ref, price, now)
            self.ok(201 if created else 200, transaction_json(row, now))

        def get_order(self, order_id: str):
            client = self.require_client()
            row = service.get_order(app.store, order_id, client.name)
            if row is None:
                raise service.ApiError(404, "not_found", "transaksi tidak ada")
            self.ok(200, transaction_json(row, app.clock()))

        def webhook(self):
            if not app.listener_ok(self.headers.get("Authorization")):
                raise service.ApiError(401, "unauthorized", "token listener salah")
            payload = self.read_json()
            if not isinstance(payload, dict):
                raise service.ApiError(400, "invalid_json", "body harus objek JSON")
            r = service.handle_notification(app.store, payload, app.clock(), app.config.dana_user)
            log.info("webhook -> %s payment=%s order=%s %s", r.outcome, r.payment_id, r.order_id, r.detail)
            self.send_json(200, {"outcome": r.outcome, "payment_id": r.payment_id, "order_id": r.order_id})

        def heartbeat(self):
            if not app.listener_ok(self.headers.get("Authorization")):
                raise service.ApiError(401, "unauthorized", "token listener salah")
            app.store.set_state("last_heartbeat", str(app.clock()))
            self.send_json(200, {"ok": True})

        def admin_history(self):
            # Lokal saja: tunnel Cloudflare hanya meneruskan /api/v1/transactions* dan /healthz (runbook Ops).
            if not app.listener_ok(self.headers.get("Authorization")):
                raise service.ApiError(401, "unauthorized", "token listener salah")
            query = parse_qs(self.path.partition("?")[2])
            try:
                limit = int(query.get("limit", ["50"])[0])
            except ValueError:
                limit = 50
            self.ok(200, service.history(app.store, app.clock(), limit))

        def do_GET(self):
            self.dispatch("GET")

        def do_POST(self):
            self.dispatch("POST")

    return Handler


def make_server(app: App, host: str = "127.0.0.1", port: int = 8766) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), make_handler(app))
    server.daemon_threads = True
    return server
