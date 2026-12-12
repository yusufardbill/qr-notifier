"""Dead-man switch healthchecks.io (runbook Ops §4): ping tiap 5 menit bila SQLite sehat.

Bila listener pernah mengirim heartbeat tapi sudah > 30 menit diam, kirim ke `/fail` supaya check jadi merah
dengan pesan jelas (app hidup, listener mati). Kegagalan ping hanya di-log.
"""
import logging
import threading
import time
import urllib.request

log = logging.getLogger("qrnotifier.health")
INTERVAL_S = 300
TIMEOUT_S = 10
# Relay Bridge kirim heartbeat dari Watchdog (~10 menit, bisa tertunda Doze). 30 menit = ~2 siklus terlewat.
HEARTBEAT_STALE_MS = 30 * 60 * 1000


def ping_target(store, base_url: str, now_ms: int) -> tuple[str | None, str]:
    """Return (url, alasan). url None = jangan ping (SQLite tidak sehat)."""
    if not store.ping():
        return None, "sqlite tidak bisa diakses"
    last = store.get_state("last_heartbeat")
    if last is not None and now_ms - int(last) > HEARTBEAT_STALE_MS:
        return base_url.rstrip("/") + "/fail", f"listener diam {(now_ms - int(last)) // 60000} menit"
    return base_url, "ok"


def ping_once(store, base_url: str, now_ms: int, opener=urllib.request.urlopen) -> None:
    url, reason = ping_target(store, base_url, now_ms)
    if url is None:
        log.warning("healthchecks dilewati: %s", reason)
        return
    try:
        req = urllib.request.Request(url, data=reason.encode(), method="POST")
        with opener(req, timeout=TIMEOUT_S):
            pass
    except Exception as e:
        log.warning("ping healthchecks gagal: %s", e)


def run(store, base_url: str, stop: threading.Event) -> None:
    if not base_url:
        log.info("HEALTHCHECKS_PING_URL kosong, ping dilewati")
        return
    while not stop.is_set():
        try:
            ping_once(store, base_url, int(time.time() * 1000))
        except Exception:
            log.exception("health loop error")
        stop.wait(INTERVAL_S)
