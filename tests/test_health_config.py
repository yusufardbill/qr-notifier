import json
import os
import unittest
from unittest import mock

from qrnotifier import config, health
from tests.helpers import STATIC, temp_store

NOW = 1_765_500_000_000
GOOD_CLIENTS = json.dumps({"cekservis": {"api_key_sha256": "a" * 64,
                                         "callback_url": "https://cekservis.example/cb",
                                         "hmac_secret": "s" * 40}})


class HealthTest(unittest.TestCase):
    def setUp(self):
        self.store = temp_store()

    def test_ok_without_heartbeat(self):
        self.assertEqual(health.ping_target(self.store, "https://hc/abc", NOW), ("https://hc/abc", "ok"))

    def test_fail_when_listener_stale(self):
        self.store.set_state("last_heartbeat", str(NOW - 20 * 60 * 1000))
        self.assertEqual(health.ping_target(self.store, "https://hc/abc", NOW)[1], "ok")
        self.store.set_state("last_heartbeat", str(NOW - 31 * 60 * 1000))
        url, reason = health.ping_target(self.store, "https://hc/abc", NOW)
        self.assertEqual(url, "https://hc/abc/fail")
        self.assertIn("listener", reason)

    def test_skip_when_db_broken(self):
        with mock.patch.object(self.store, "ping", return_value=False):
            self.assertIsNone(health.ping_target(self.store, "https://hc/abc", NOW)[0])

    def test_ping_errors_do_not_raise(self):
        def boom(*a, **k):
            raise OSError("no network")
        health.ping_once(self.store, "https://hc/abc", NOW, opener=boom)


class ConfigTest(unittest.TestCase):
    def env(self, **over):
        base = {"QRIS_STATIC": STATIC, "LISTENER_TOKEN": "t" * 40, "CLIENTS": GOOD_CLIENTS}
        base.update(over)
        return mock.patch.dict(os.environ, {k: v for k, v in base.items() if v is not None}, clear=True)

    def test_loads(self):
        with self.env(HEALTHCHECKS_PING_URL="https://hc/x"):
            cfg = config.load("/nonexistent/.env")
        self.assertEqual(cfg.port, 8766)
        self.assertEqual(cfg.dana_user, "0")
        self.assertEqual(cfg.healthchecks_ping_url, "https://hc/x")
        self.assertIn("cekservis", cfg.clients)

    def test_rejects(self):
        bad = [
            {"QRIS_STATIC": None},
            {"QRIS_STATIC": STATIC[:-1] + "X"},
            {"LISTENER_TOKEN": "short"},
            {"CLIENTS": "not json"},
            {"CLIENTS": json.dumps({"cekservis": {"api_key_sha256": "plain-key"}})},
            {"CLIENTS": json.dumps({"cekservis": {"api_key_sha256": "a" * 64, "callback_url": "http://x",
                                                  "hmac_secret": "s" * 40}})},
            {"CLIENTS": json.dumps({"cekservis": {"api_key_sha256": "a" * 64, "callback_url": "https://x",
                                                  "hmac_secret": "short"}})},
        ]
        for over in bad:
            with self.env(**over), self.assertRaises(config.ConfigError, msg=over):
                config.load("/nonexistent/.env")


if __name__ == "__main__":
    unittest.main()
