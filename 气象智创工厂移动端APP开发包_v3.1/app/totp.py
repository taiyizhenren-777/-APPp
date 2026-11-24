"""TOTP 两步验证：不依赖第三方库。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse

PERIOD = 30
DIGITS = 6


def generate_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _key(secret: str) -> bytes:
    padding = "=" * (-len(secret) % 8)
    return base64.b32decode(secret.upper() + padding)


def hotp(secret: str, counter: int, digits: int = DIGITS) -> str:
    digest = hmac.new(_key(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** digits)).zfill(digits)


def totp(secret: str, timestamp: float | None = None, period: int = PERIOD) -> str:
    return hotp(secret, int((timestamp or time.time()) // period))


def verify(secret: str, code: str, window: int = 1, timestamp: float | None = None) -> bool:
    code = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(code) != DIGITS or not secret:
        return False
    now = int((timestamp or time.time()) // PERIOD)
    for offset in range(-window, window + 1):
        if hmac.compare_digest(hotp(secret, now + offset), code):
            return True
    return False


def otpauth_uri(secret: str, username: str, issuer: str = "气象工作台") -> str:
    label = urllib.parse.quote("%s:%s" % (issuer, username))
    params = urllib.parse.urlencode({
        "secret": secret, "issuer": issuer, "algorithm": "SHA1",
        "digits": DIGITS, "period": PERIOD,
    })
    return "otpauth://totp/%s?%s" % (label, params)


def recovery_codes(count: int = 8) -> list:
    return [secrets.token_hex(4) for _ in range(count)]


def hash_code(code: str) -> str:
    return hashlib.sha256(("ws2fa:" + code).encode("utf-8")).hexdigest()