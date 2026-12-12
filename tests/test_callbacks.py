import json
import unittest

from qrnotifier import callbacks, service, signing
from qrnotifier.config import Client
from tests.helpers import STATIC, temp_store

T0 = 1_765_500_000_000
SECRET = "s" * 40
CLIENTS = {"cekservis": Client("cekservis", "0" * 64, "https://cekservis.example/cb", SECRET)}


class FakePost:
    def __init__(self, results):
        self.results, self.calls = list(results), []

    def __call__(self, url, body, headers):
        self.calls.append((url, body, headers))
        return self.results.pop(0)


class SigningTest(unittest.TestCase):
    def test_reference_and_verify(self):
        import hashlib, hmac
        body = b'{"a":1}'
        expected = "sha256=" + hmac.new(SECRET.encode(), b"1700000000." + body, hashlib.sha256).hexdigest()
        self.assertEqual(signing.sign(SECRET, 1700000000, body), expected)
        self.assertTrue(signing.verify(SECRET, "1700000000", body, expected, now=1700000100))
        self.assertFalse(signing.verify(SECRET, "1700000000", body, expected, now=1700000400))
        self.assertFalse(signing.verify(SECRET, "1700000000", b'{"a":2}', expected, now=1700000000))
        self.assertFalse(signing.verify(SECRET, "abc", body, expected, now=1700000000))


class WorkerTest(unittest.TestCase):
    def setUp(self):
        self.store = temp_store()
        self.order, _ = service.create_order(self.store, STATIC, "cekservis", "r1", 20000, T0)
        service.mark_paid_manual(self.store, self.order["id"], T0 + 1000)

    def cb(self):
        with self.store.read() as con:
            return con.execute("SELECT * FROM callbacks").fetchone()

    def test_success_signed_payload(self):
        post = FakePost([(True, "HTTP 200")])
        self.assertEqual(callbacks.process_due(self.store, CLIENTS, T0 + 2000, post), 1)
        url, body, headers = post.calls[0]
        self.assertEqual(url, "https://cekservis.example/cb")
        data = json.loads(body)
        self.assertEqual(data["event"], "transaction.paid")
        self.assertEqual(headers["X-QRN-Event"], "transaction.paid")
        self.assertEqual(headers["X-QRN-Delivery"], self.cb()["delivery_id"])
        self.assertEqual(data["transaction_id"], self.order["id"])
        self.assertEqual(data["external_order_id"], "r1")
        self.assertEqual(data["total_amount"], self.order["amount"])
        self.assertEqual(data["status"], "PAID")
        self.assertTrue(signing.verify(SECRET, headers["X-QRN-Timestamp"], body, headers["X-QRN-Signature"],
                                       now=(T0 + 2000) / 1000))
        self.assertEqual(self.cb()["status"], "sent")
        self.assertEqual(callbacks.process_due(self.store, CLIENTS, T0 + 10_000, post), 0)

    def test_retry_schedule_then_failed(self):
        post = FakePost([(False, "HTTP 500")] * callbacks.MAX_ATTEMPTS)
        now = T0 + 2000
        deliveries = set()
        for i in range(callbacks.MAX_ATTEMPTS):
            self.assertEqual(callbacks.process_due(self.store, CLIENTS, now, post), 1)
            deliveries.add(post.calls[-1][2]["X-QRN-Delivery"])
            row = self.cb()
            self.assertEqual(row["attempts"], i + 1)
            if i < callbacks.MAX_ATTEMPTS - 1:
                self.assertEqual(row["status"], "pending")
                delay = callbacks.RETRY_DELAYS[i] * 1000
                self.assertEqual(row["next_attempt_at"], now + delay)
                self.assertEqual(callbacks.process_due(self.store, CLIENTS, now + delay - 1, post), 0)
                now += delay
        self.assertEqual(self.cb()["status"], "failed")
        self.assertEqual(len(deliveries), 1)  # delivery id sama untuk semua percobaan

    def test_resend_after_failure(self):
        with self.store.tx() as con:
            con.execute("UPDATE callbacks SET status = 'failed'")
        callbacks.resend(self.store, self.order["id"], T0 + 5000)
        post = FakePost([(True, "HTTP 200")])
        self.assertEqual(callbacks.process_due(self.store, CLIENTS, T0 + 5000, post), 1)

    def test_resend_requires_paid(self):
        other, _ = service.create_order(self.store, STATIC, "cekservis", "r2", 20000, T0)
        with self.assertRaises(ValueError):
            callbacks.resend(self.store, other["id"], T0)

    def test_client_without_url_fails_immediately(self):
        clients = {"cekservis": Client("cekservis", "0" * 64, "", "")}
        callbacks.process_due(self.store, clients, T0 + 2000, FakePost([]))
        self.assertEqual(self.cb()["status"], "failed")


if __name__ == "__main__":
    unittest.main()
