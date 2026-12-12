"""Tanda tangan callback (docs/engineering/api-contract.md §4)."""
import hashlib
import hmac


def sign(secret: str, timestamp: int, body: bytes) -> str:
    mac = hmac.new(secret.encode(), str(timestamp).encode() + b"." + body, hashlib.sha256)
    return "sha256=" + mac.hexdigest()


def verify(secret: str, timestamp: str, body: bytes, signature: str, now: float, max_skew: int = 300) -> bool:
    if not timestamp.isdigit() or abs(now - int(timestamp)) > max_skew:
        return False
    return hmac.compare_digest(sign(secret, int(timestamp), body), signature)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()
