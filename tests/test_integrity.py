"""
tests/test_integrity.py
==========================
Unit tests for core/integrity.py.
"""
from core import integrity as ig


def test_integrity_detects_tampering(tmp_path):
    target = tmp_path / "doc.txt"
    target.write_text("original content")

    checker = ig.IntegrityChecker(db_path=str(tmp_path / "integrity.db"))
    ok, _ = checker.record(str(target))
    assert ok

    ok, verify = checker.verify(str(target))
    assert ok and verify["ok"] is True

    target.write_text("TAMPERED content")
    ok, verify2 = checker.verify(str(target))
    assert ok and verify2["ok"] is False


def test_integrity_verify_without_record_fails(tmp_path):
    target = tmp_path / "never_recorded.txt"
    target.write_text("x")
    checker = ig.IntegrityChecker(db_path=str(tmp_path / "integrity.db"))
    ok, err = checker.verify(str(target))
    assert not ok
