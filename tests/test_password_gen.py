"""
tests/test_password_gen.py
=============================
Unit tests for core/password_gen.py.
"""
from core import password_gen as pg


def test_generate_password_length_and_charset():
    ok, res = pg.generate_password(16, use_symbols=False)
    assert ok
    assert len(res["password"]) == 16
    assert not any(ch in "!@#$%^&*()" for ch in res["password"])


def test_generate_password_rejects_too_short():
    ok, err = pg.generate_password(3)
    assert not ok


def test_entropy_increases_with_charset_diversity():
    weak = pg.calculate_entropy("abc")
    strong = pg.calculate_entropy("Xk9$mPq2vL7Tz")
    assert strong["bits"] > weak["bits"]


def test_generate_passphrase_word_count():
    ok, res = pg.generate_passphrase(word_count=6)
    assert ok
    assert len(res["password"].split("-")) == 6
