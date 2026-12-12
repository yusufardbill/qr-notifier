"""Konfigurasi dari .env + environment. Gagal cepat bila ada yang kurang."""
import json
import os
import re
from dataclasses import dataclass, field

from . import qris


@dataclass(frozen=True)
class Client:
    name: str
    api_key_sha256: str
    callback_url: str
    hmac_secret: str


@dataclass(frozen=True)
class Config:
    port: int
    database_path: str
    qris_static: str
    listener_token: str
    clients: dict = field(default_factory=dict)
    dana_user: str = "0"
    healthchecks_ping_url: str = ""


class ConfigError(ValueError):
    pass


def load_env_file(path: str) -> None:
    """KEY=VALUE per baris; tidak menimpa variabel yang sudah ada di environment."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def parse_clients(raw: str) -> dict:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ConfigError(f"CLIENTS bukan JSON valid: {e}") from None
    if not isinstance(data, dict) or not data:
        raise ConfigError("CLIENTS harus objek JSON berisi minimal satu aplikasi")
    clients = {}
    for name, c in data.items():
        if not re.fullmatch(r"[a-z0-9_-]{1,32}", name):
            raise ConfigError(f"nama aplikasi tidak valid: {name!r}")
        key_hash = str(c.get("api_key_sha256", "")).lower()
        if not re.fullmatch(r"[0-9a-f]{64}", key_hash):
            raise ConfigError(f"{name}: api_key_sha256 harus 64 hex (pakai `python -m qrnotifier hash-key`)")
        url = str(c.get("callback_url", ""))
        if url and not url.startswith("https://"):
            raise ConfigError(f"{name}: callback_url wajib https://")
        secret = str(c.get("hmac_secret", ""))
        if url and len(secret) < 32:
            raise ConfigError(f"{name}: hmac_secret minimal 32 karakter")
        clients[name] = Client(name, key_hash, url, secret)
    return clients


def load(env_file: str = ".env") -> Config:
    load_env_file(env_file)
    e = os.environ
    missing = [k for k in ("QRIS_STATIC", "LISTENER_TOKEN", "CLIENTS") if not e.get(k)]
    if missing:
        raise ConfigError("variabel wajib belum diisi: " + ", ".join(missing))
    try:
        qris.validate_static(e["QRIS_STATIC"])
    except qris.QrisError as err:
        raise ConfigError(f"QRIS_STATIC tidak valid: {err}") from None
    if len(e["LISTENER_TOKEN"]) < 32:
        raise ConfigError("LISTENER_TOKEN minimal 32 karakter")
    return Config(
        port=int(e.get("PORT", "8766")),
        database_path=e.get("DATABASE_PATH", "./data/qr.db"),
        qris_static=e["QRIS_STATIC"].strip(),
        listener_token=e["LISTENER_TOKEN"],
        clients=parse_clients(e["CLIENTS"]),
        dana_user=e.get("DANA_USER_ID", "0"),
        healthchecks_ping_url=e.get("HEALTHCHECKS_PING_URL", "").strip(),
    )
