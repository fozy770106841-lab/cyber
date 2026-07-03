"""
core/totp.py
=============
TOTP (Time-based One-Time Password) generator, RFC 6238 / RFC 4226.
NO UI IMPORTS. NO external dependency — implemented directly on Python's
stdlib (hmac, hashlib, base64, time, secrets) since this is a small,
well-specified algorithm and avoiding a dependency keeps the install
footprint minimal.

This lets a Vault entry store a "totp_secret" (the base32 string a service
shows you when you scan its 2FA QR code) and the app can then generate the
same rolling 6-digit codes an authenticator app like Google Authenticator
or Authy would.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from typing import Tuple, Union

Result = Tuple[bool, Union[str, dict]]

DEFAULT_PERIOD = 30      # seconds per code, per RFC 6238 default
DEFAULT_DIGITS = 6
DEFAULT_ALGO = "SHA1"    # the de-facto standard used by virtually every 2FA service


def generate_secret(length: int = 20) -> str:
    """Generates a random base32 secret (160 bits by default — standard for TOTP)."""
    raw = secrets.token_bytes(length)
    return base64.b32encode(raw).decode("utf-8").rstrip("=")


def _normalize_secret(secret: str) -> bytes:
    """Base32 secrets from real services often have spaces/lowercase — normalize before decoding."""
    cleaned = secret.strip().replace(" ", "").upper()
    padding = "=" * ((8 - len(cleaned) % 8) % 8)
    return base64.b32decode(cleaned + padding)


def _hotp(key: bytes, counter: int, digits: int, algo: str) -> str:
    algo_map = {"SHA1": hashlib.sha1, "SHA256": hashlib.sha256, "SHA512": hashlib.sha512}
    digestmod = algo_map.get(algo.upper(), hashlib.sha1)

    counter_bytes = struct.pack(">Q", counter)
    h = hmac.new(key, counter_bytes, digestmod).digest()

    offset = h[-1] & 0x0F
    truncated = struct.unpack(">I", h[offset:offset + 4])[0] & 0x7FFFFFFF
    code = truncated % (10 ** digits)
    return str(code).zfill(digits)


def generate_totp(
    secret: str,
    period: int = DEFAULT_PERIOD,
    digits: int = DEFAULT_DIGITS,
    algo: str = DEFAULT_ALGO,
    timestamp: float = None,
) -> Result:
    """Returns the current TOTP code plus how many seconds remain before it rotates."""
    try:
        if not secret or not secret.strip():
            return False, "No TOTP secret provided."
        key = _normalize_secret(secret)
        ts = timestamp if timestamp is not None else time.time()
        counter = int(ts // period)
        code = _hotp(key, counter, digits, algo)
        seconds_remaining = period - int(ts % period)
        return True, {"code": code, "seconds_remaining": seconds_remaining, "period": period}
    except Exception as e:
        return False, f"Invalid TOTP secret or generation failed: {e}"


def verify_totp(secret: str, code: str, period: int = DEFAULT_PERIOD,
                 digits: int = DEFAULT_DIGITS, algo: str = DEFAULT_ALGO, window: int = 1) -> Result:
    """
    Checks `code` against the secret, allowing +/- `window` time-steps of
    clock drift tolerance (the standard practice for TOTP verification).
    """
    try:
        if not secret or not code:
            return False, "Secret and code are both required."
        key = _normalize_secret(secret)
        now_counter = int(time.time() // period)
        for offset in range(-window, window + 1):
            candidate = _hotp(key, now_counter + offset, digits, algo)
            if hmac.compare_digest(candidate, code.strip()):
                return True, {"valid": True}
        return True, {"valid": False}
    except Exception as e:
        return False, f"Verification failed: {e}"


def build_otpauth_uri(secret: str, account_name: str, issuer: str = "CipherMaster Pro") -> str:
    """
    Builds a standard otpauth:// URI (the same format QR codes encode) so
    the secret can be shared with a phone authenticator app if needed.
    """
    import urllib.parse
    label = urllib.parse.quote(f"{issuer}:{account_name}")
    params = urllib.parse.urlencode({"secret": secret, "issuer": issuer})
    return f"otpauth://totp/{label}?{params}"
