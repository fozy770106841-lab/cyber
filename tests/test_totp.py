"""
tests/test_totp.py
=====================
Unit tests for core/totp.py.
"""
import base64

from core import totp as totp_lib


def test_totp_matches_rfc6238_vector():
    secret_b32 = base64.b32encode(b"12345678901234567890").decode()
    ok, res = totp_lib.generate_totp(secret_b32, digits=8, timestamp=59)
    assert ok and res["code"] == "94287082"


def test_totp_verify_roundtrip():
    secret = totp_lib.generate_secret()
    ok, res = totp_lib.generate_totp(secret)
    assert ok
    ok2, verify = totp_lib.verify_totp(secret, res["code"])
    assert ok2 and verify["valid"] is True

    ok3, verify_wrong = totp_lib.verify_totp(secret, "000000")
    assert ok3 and verify_wrong["valid"] is False


def test_totp_invalid_secret_fails():
    ok, err = totp_lib.generate_totp("not valid base32!!!")
    assert not ok
