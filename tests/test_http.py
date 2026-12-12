import base64
import json
import threading
import unittest
import urllib.error
import urllib.request

from qrnotifier import signing
from qrnotifier.config import Client, Config
from qrnotifier.http_app import App, make_server
from tests.helpers import STATIC, temp_store

API_KEY = "key-cekservis-" + "x" * 30
OTHER_KEY = "key-cekkbli-" + "y" * 30
LISTENER = "listener-" + "z" * 40


class HttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.now = [1_765_500_000_000]
        cfg = Config(port=0, database_path="", qris_static=STATIC, listener_token=LISTENER, clients={
            "cekservis": Client("cekservis", signing.sha256_hex(API_KEY), "https://c.example/cb", "s" * 40),
            "cekkbli": Client("cekkbli", signing.sha256_hex(OTHER_KEY), "", ""),
        })
        cls.store = temp_store()
        cls.server = make_server(App(cfg, cls.store, clock=lambda: cls.now[0]), "127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, method, path, body=None, token=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read())

    def test_healthz_no_auth(self):
        self.assertEqual(self.call("GET", "/healthz"), (200, {"ok": True}))

    def create(self, ref, amount, token=API_KEY, **extra):
        status, body = self.call("POST", "/api/v1/transactions", {"external_order_id": ref, "amount": amount, **extra},
                                 token)
        return status, body.get("data") if body.get("success") else body

    def test_order_flow_end_to_end(self):
        status, order = self.create("INV-2026-001", 20000, customer_name="Budi Santoso", payment_method="QRIS")
        self.assertEqual(status, 201)
        self.assertEqual(order["status"], "PENDING")
        self.assertEqual(order["external_order_id"], "INV-2026-001")
        self.assertEqual(order["total_amount"], 20000 + order["unique_code"])
        self.assertEqual(order["base_amount"], 20000)
        self.assertTrue(base64.b64decode(order["qr_image_base64"]).startswith(b"\x89PNG"))
        self.assertRegex(order["expires_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
        self.assertIsNone(order["checkout_url"])
        self.assertNotIn("Budi", json.dumps(order))

        status, again = self.create("INV-2026-001", 20000)
        self.assertEqual((status, again["transaction_id"]), (200, order["transaction_id"]))

        text = f"Rp{order['total_amount']:,} diterima di ShaziaDev, Service.".replace(",", ".")
        notif = {"pkg": "id.dana", "user": 0, "title": "DANA", "text": text, "key": "0|id.dana|7|null|10262",
                 "post_time": self.now[0] + 1000}
        self.now[0] += 2000
        status, r = self.call("POST", "/webhook", notif, LISTENER)
        self.assertEqual((status, r["outcome"], r["order_id"]), (200, "matched", order["transaction_id"]))
        status, r = self.call("POST", "/webhook", notif, LISTENER)
        self.assertEqual((status, r["outcome"]), (200, "duplicate"))

        status, got = self.call("GET", f"/api/v1/transactions/{order['transaction_id']}", token=API_KEY)
        self.assertEqual((status, got["success"], got["data"]["status"], got["data"]["paid_source"]),
                         (200, True, "PAID", "auto"))

    def test_auth(self):
        self.assertEqual(self.create("a", 1000, token=None)[0], 401)
        self.assertEqual(self.create("a", 1000, token="wrong")[0], 401)
        # Token listener tidak bisa dipakai sebagai API key, dan sebaliknya.
        self.assertEqual(self.create("a", 1000, token=LISTENER)[0], 401)
        self.assertEqual(self.call("POST", "/webhook", {"pkg": "id.dana"}, API_KEY)[0], 401)
        self.assertEqual(self.call("POST", "/webhook", {"pkg": "id.dana"})[0], 401)
        self.assertEqual(self.call("POST", "/heartbeat", {}, None)[0], 401)
        self.assertEqual(self.call("POST", "/heartbeat", {}, LISTENER), (200, {"ok": True}))

    def test_order_hidden_from_other_client(self):
        _, order = self.create("u2", 10000)
        tid = order["transaction_id"]
        self.assertEqual(self.call("GET", f"/api/v1/transactions/{tid}", token=OTHER_KEY)[0], 404)
        self.assertEqual(self.call("GET", f"/api/v1/transactions/{tid}")[0], 401)

    def test_validation_errors(self):
        status, body = self.create("a", 500)
        self.assertEqual((status, body["success"], body["error"]["code"]), (400, False, "invalid_amount"))
        status, body = self.call("POST", "/api/v1/transactions", raw=b"{nope", token=API_KEY)
        self.assertEqual((status, body["error"]["code"]), (400, "invalid_json"))
        status, body = self.call("POST", "/api/v1/transactions", raw=b"x" * 20000, token=API_KEY)
        self.assertEqual(status, 413)

    def test_admin_history_needs_listener_token(self):
        self.assertEqual(self.call("GET", "/admin/history")[0], 401)
        self.assertEqual(self.call("GET", "/admin/history", token=API_KEY)[0], 401)   # api key app tidak cukup
        status, body = self.call("GET", "/admin/history?limit=5", token=LISTENER)
        self.assertEqual(status, 200)
        self.assertEqual(set(body["data"]), {"now", "summary", "orders", "payments"})
        self.assertLessEqual(len(body["data"]["orders"]), 5)
        self.assertEqual(self.call("GET", "/admin/history?limit=x", token=LISTENER)[0], 200)

    def test_unknown_routes_404(self):
        for method, path in (("GET", "/"), ("GET", "/webhook"), ("GET", "/api/v1/transactions/short"),
                             ("POST", "/orders"), ("POST", "/admin")):
            self.assertEqual(self.call(method, path, {} if method == "POST" else None)[0], 404, path)


if __name__ == "__main__":
    unittest.main()
