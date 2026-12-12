import random
import unittest

from qrnotifier import qris, service
from qrnotifier.service import GRACE_MS, TTL_MS, ApiError
from tests.helpers import STATIC, temp_store

T0 = 1_765_500_000_000


def notif(amount_text, key="k1", post_time=None, pkg="id.dana", user=0, title="DANA"):
    p = {"pkg": pkg, "user": user, "title": title, "text": f"Kamu menerima {amount_text}", "key": key}
    if post_time is not None:
        p["post_time"] = post_time
    return p


class PickCodeTest(unittest.TestCase):
    def test_avoids_used_amounts(self):
        used = {20000 + c for c in range(1, 999)}  # hanya 999 yang bebas
        self.assertEqual(service.pick_unique_code(20000, used), 999)

    def test_exhausted(self):
        self.assertIsNone(service.pick_unique_code(20000, {20000 + c for c in range(1, 1000)}))

    def test_range(self):
        rng = random.Random(1)
        for _ in range(200):
            self.assertTrue(1 <= service.pick_unique_code(10000, set(), rng) <= 999)


class ValidateTest(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(service.validate_create({"external_order_id": " a ", "amount": 1000}), ("a", 1000))
        # Request QRISGate apa adanya diterima; customer_name diabaikan.
        self.assertEqual(service.validate_create({"external_order_id": "INV-2026-001", "amount": 150000,
                                                  "customer_name": "Budi Santoso", "payment_method": "QRIS"}),
                         ("INV-2026-001", 150000))

    def test_bad(self):
        R = "external_order_id"
        for body in (None, [], {"amount": 1000}, {R: "", "amount": 1000},
                     {R: "x" * 201, "amount": 1000}, {R: "a", "amount": 999},
                     {R: "a", "amount": 9_999_001}, {R: "a", "amount": "1000"},
                     {R: "a", "amount": 1000.0}, {R: "a", "amount": True},
                     {R: "a", "amount": 1000, "payment_method": "VA"}):
            with self.assertRaises(ApiError, msg=body):
                service.validate_create(body)


class CreateOrderTest(unittest.TestCase):
    def setUp(self):
        self.store = temp_store()

    def create(self, ref="r1", price=20000, now=T0, client="cekservis"):
        return service.create_order(self.store, STATIC, client, ref, price, now)

    def test_creates_dynamic_order(self):
        row, created = self.create()
        self.assertTrue(created)
        self.assertRegex(row["id"], r"^trx_[0-9A-Za-z]{16}$")
        self.assertEqual(row["amount"], 20000 + row["unique_code"])
        self.assertEqual(dict(qris.parse_tlv(row["qris"]))["54"], str(row["amount"]))
        self.assertEqual(row["expires_at"], T0 + TTL_MS)
        self.assertEqual(service.order_status(row, T0), "PENDING")
        self.assertEqual(service.order_status(row, T0 + TTL_MS), "EXPIRED")

    def test_same_ref_reused(self):
        a, _ = self.create()
        b, created = self.create(now=T0 + 60_000)
        self.assertFalse(created)
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(a["unique_code"], b["unique_code"])

    def test_same_ref_different_price_conflict(self):
        self.create()
        with self.assertRaises(ApiError) as cm:
            self.create(price=40000)
        self.assertEqual(cm.exception.code, "external_order_id_conflict")

    def test_same_ref_after_expiry_creates_new(self):
        a, _ = self.create()
        b, created = self.create(now=T0 + TTL_MS)
        self.assertTrue(created)
        self.assertNotEqual(a["amount"], b["amount"])  # a masih dalam grace

    def test_ref_scoped_per_client(self):
        a, _ = self.create(client="cekservis")
        b, created = self.create(client="cekkbli")
        self.assertTrue(created)
        self.assertNotEqual(a["id"], b["id"])

    def test_amounts_unique_across_prices(self):
        amounts = set()
        for i in range(300):
            row, _ = self.create(ref=f"a{i}", price=20000)
            amounts.add(row["amount"])
            row, _ = self.create(ref=f"b{i}", price=20100)
            amounts.add(row["amount"])
        self.assertEqual(len(amounts), 600)

    def test_exhausted_then_freed_after_grace(self):
        for i in range(999):
            self.create(ref=f"r{i}", price=1000)
        with self.assertRaises(ApiError) as cm:
            self.create(ref="extra", price=1000)
        self.assertEqual(cm.exception.code, "codes_exhausted")
        row, created = self.create(ref="extra", price=1000, now=T0 + TTL_MS + GRACE_MS)
        self.assertTrue(created)


class NotificationTest(unittest.TestCase):
    def setUp(self):
        self.store = temp_store()
        self.order, _ = service.create_order(self.store, STATIC, "cekservis", "r1", 20000, T0)
        self.amount_text = f"Rp{self.order['amount']:,}".replace(",", ".")

    def handle(self, payload, now):
        return service.handle_notification(self.store, payload, now)

    def order_row(self):
        return service.get_order(self.store, self.order["id"])

    def callbacks(self):
        with self.store.read() as con:
            return con.execute("SELECT * FROM callbacks").fetchall()

    def test_match_on_time(self):
        r = self.handle(notif(self.amount_text), T0 + 60_000)
        self.assertEqual(r.outcome, "matched")
        row = self.order_row()
        self.assertEqual(row["status"], "PAID")
        self.assertEqual(row["late"], 0)
        self.assertEqual(row["paid_source"], "auto")
        self.assertEqual(len(self.callbacks()), 1)

    def test_match_in_grace_is_late(self):
        r = self.handle(notif(self.amount_text), T0 + TTL_MS + 60_000)
        self.assertEqual(r.outcome, "matched")
        self.assertEqual(self.order_row()["late"], 1)

    def test_after_grace_unmatched(self):
        r = self.handle(notif(self.amount_text), T0 + TTL_MS + GRACE_MS)
        self.assertEqual((r.outcome, r.detail), ("unmatched", "no_order"))
        self.assertEqual(self.order_row()["status"], "PENDING")
        self.assertEqual(len(service.list_unmatched(self.store)), 1)

    def test_duplicate_not_processed_twice(self):
        self.handle(notif(self.amount_text, key="same", post_time=T0 + 1000), T0 + 2000)
        r = self.handle(notif(self.amount_text, key="same", post_time=T0 + 1000), T0 + 3000)
        self.assertEqual(r.outcome, "duplicate")
        self.assertEqual(len(self.callbacks()), 1)

    def test_without_post_time_nothing_dropped(self):
        a = self.handle(notif("Rp20.000", key="x"), T0 + 1000)
        b = self.handle(notif("Rp20.000", key="x"), T0 + 2000)
        self.assertEqual((a.outcome, b.outcome), ("unmatched", "unmatched"))
        self.assertEqual(len(service.list_unmatched(self.store)), 2)

    def test_double_payment_goes_unmatched(self):
        self.handle(notif(self.amount_text, key="a"), T0 + 1000)
        r = self.handle(notif(self.amount_text, key="b"), T0 + 2000)
        self.assertEqual((r.outcome, r.detail), ("unmatched", "already_paid"))

    def test_wrong_amount_unmatched(self):
        r = self.handle(notif("Rp20.000"), T0 + 1000)
        self.assertEqual((r.outcome, r.detail), ("unmatched", "no_order"))

    def test_not_incoming_not_matched_but_kept(self):
        p = notif(self.amount_text)
        p["text"] = f"Pembayaran {self.amount_text} berhasil"
        r = self.handle(p, T0 + 1000)
        self.assertEqual((r.outcome, r.detail), ("unmatched", "not_incoming"))
        self.assertEqual(self.order_row()["status"], "PENDING")

    def test_unparsed_kept(self):
        p = notif("")
        p["text"] = "Kamu menerima uang"
        r = self.handle(p, T0 + 1000)
        self.assertEqual((r.outcome, r.detail), ("unmatched", "amount_unparsed"))

    def test_promo_is_noise_hidden_but_kept(self):
        # Sampel E2E 2026-12-12: promo DANA, tanpa nominal dan tanpa kata uang masuk.
        p = notif("")
        p.update(title="DANA", text="Peluang menang trip Korea! Cek sekarang", channel="fcm_default_channel_sound_1")
        r = self.handle(p, T0 + 1000)
        self.assertEqual((r.outcome, r.detail), ("unmatched", "noise"))
        self.assertEqual(service.list_unmatched(self.store), [])
        self.assertEqual(len(service.list_unmatched(self.store, include_noise=True)), 1)
        # Promo yang menyebut nominal tetap tampil (bisa saja format pembayaran baru).
        p2 = notif("")
        p2.update(key="k2", text="Cashback Rp10.000 untuk transaksi pertama")
        self.assertEqual(self.handle(p2, T0 + 2000).detail, "not_incoming")
        self.assertEqual(len(service.list_unmatched(self.store)), 1)

    def test_old_promo_rows_reclassified_on_open(self):
        from qrnotifier.db import Store
        p = notif("")
        p["text"] = "Peluang menang trip Korea!"
        pid = self.handle(p, T0 + 1000).payment_id
        q = notif("", key="k2")
        q["text"] = "Kamu menerima uang"                      # incoming tanpa nominal: tetap terlihat
        self.handle(q, T0 + 2000)
        with self.store.tx() as con:                          # tiru data lama sebelum aturan noise
            con.execute("UPDATE payments SET note = 'amount_unparsed' WHERE id = ?", (pid,))
        Store(self.store.path)
        self.assertEqual([r["note"] for r in service.list_unmatched(self.store)], ["amount_unparsed"])

    def test_amount_from_big_text(self):
        p = notif("")
        p.update(title="Pembayaran Masuk", text="", big_text=f"{self.amount_text} diterima di ShaziaDev, Service.")
        self.assertEqual(self.handle(p, T0 + 1000).outcome, "matched")

    def test_other_app_or_clone_ignored(self):
        self.assertEqual(self.handle(notif(self.amount_text, pkg="com.whatsapp"), T0).outcome, "ignored")
        self.assertEqual(self.handle(notif(self.amount_text, user=95), T0).outcome, "ignored")
        self.assertEqual(len(service.list_unmatched(self.store)), 0)

    def test_post_time_used_for_late_flag(self):
        # Notifikasi muncul sebelum expired tapi baru sampai setelahnya: tidak dianggap late.
        r = self.handle(notif(self.amount_text, post_time=T0 + TTL_MS - 1000), T0 + TTL_MS + 5000)
        self.assertEqual(r.outcome, "matched")
        self.assertEqual(self.order_row()["late"], 0)

    def test_implausible_post_time_ignored(self):
        r = self.handle(notif(self.amount_text, post_time=T0 + 10 * 60 * 60 * 1000), T0 + 1000)
        self.assertEqual(r.outcome, "matched")
        self.assertEqual(self.order_row()["paid_at"], T0 + 1000)


class HistoryTest(unittest.TestCase):
    def test_summary_and_lists(self):
        store = temp_store()
        paid, _ = service.create_order(store, STATIC, "cekservis", "r1", 20000, T0)
        pending, _ = service.create_order(store, STATIC, "cekservis", "r2", 30000, T0 + 1000)
        amount = f"Rp{paid['amount']:,}".replace(",", ".")
        service.handle_notification(store, notif(amount, key="a"), T0 + 2000)
        service.handle_notification(store, notif("Rp5.000", key="b"), T0 + 3000)          # no_order
        promo = notif("", key="c")
        promo["text"] = "Peluang menang trip Korea!"
        service.handle_notification(store, promo, T0 + 4000)                             # noise
        store.set_state("last_heartbeat", str(T0))

        h = service.history(store, T0 + 5000)
        self.assertEqual(h["summary"], {"today_paid_count": 1, "today_paid_total": paid["amount"],
                                        "pending_count": 1, "unmatched_count": 1, "last_heartbeat": T0})
        self.assertEqual([o["transaction_id"] for o in h["orders"]], [pending["id"], paid["id"]])
        self.assertEqual([o["status"] for o in h["orders"]], ["PENDING", "PAID"])
        self.assertEqual(len(h["payments"]), 2)                                          # promo tidak tampil
        unmatched, matched = h["payments"]
        self.assertEqual((unmatched["amount"], unmatched["matched"], unmatched["note"]), (5000, False, "no_order"))
        self.assertEqual((matched["transaction_id"], matched["external_order_id"]), (paid["id"], "r1"))
        self.assertIn("menerima", matched["text"])

    def test_today_starts_at_midnight_wib(self):
        store = temp_store()
        # 2026-12-12 16:59:59 UTC = 23:59:59 WIB; dibayar lalu dilihat 2 detik kemudian (hari berikutnya WIB).
        t = 1_797_094_799_000
        order, _ = service.create_order(store, STATIC, "cekservis", "r1", 20000, t - 60_000)
        service.mark_paid_manual(store, order["id"], t)
        self.assertEqual(service.history(store, t + 500)["summary"]["today_paid_count"], 1)
        self.assertEqual(service.history(store, t + 2000)["summary"]["today_paid_count"], 0)


class ManualTest(unittest.TestCase):
    def setUp(self):
        self.store = temp_store()
        self.order, _ = service.create_order(self.store, STATIC, "cekservis", "r1", 20000, T0)

    def test_link_unmatched_payment(self):
        r = service.handle_notification(self.store, notif("Rp20.000"), T0 + 1000)
        service.mark_paid_manual(self.store, self.order["id"], T0 + 5000, payment_id=r.payment_id)
        row = service.get_order(self.store, self.order["id"])
        self.assertEqual((row["status"], row["paid_source"], row["paid_at"]), ("PAID", "manual", T0 + 1000))
        self.assertEqual(service.list_unmatched(self.store), [])
        with self.assertRaises(ApiError):
            service.mark_paid_manual(self.store, self.order["id"], T0 + 6000)

    def test_mark_paid_without_payment(self):
        service.mark_paid_manual(self.store, self.order["id"], T0 + TTL_MS + GRACE_MS + 1)
        row = service.get_order(self.store, self.order["id"])
        self.assertEqual((row["status"], row["late"]), ("PAID", 1))

    def test_unknown_ids(self):
        with self.assertRaises(ApiError):
            service.mark_paid_manual(self.store, "nope", T0)
        with self.assertRaises(ApiError):
            service.mark_paid_manual(self.store, self.order["id"], T0, payment_id=999)


if __name__ == "__main__":
    unittest.main()
