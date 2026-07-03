"""
tests/test_csv_io.py
=======================
Unit tests for core/csv_io.py.
"""
from core import csv_io


def test_csv_export_import_roundtrip(tmp_path):
    entries = [
        {"service": "a.com", "username": "u1", "password": "p1", "notes": "n1"},
        {"service": "b.com", "username": "u2", "password": "p2", "notes": ""},
    ]
    out_path = str(tmp_path / "export.csv")
    ok, res = csv_io.export_entries_to_csv(entries, out_path)
    assert ok and res["count"] == 2

    ok2, imported = csv_io.import_entries_from_csv(out_path)
    assert ok2 and imported["count"] == 2
    assert imported["entries"][0]["service"] == "a.com"


def test_csv_import_chrome_format(tmp_path):
    csv_path = tmp_path / "chrome.csv"
    csv_path.write_text("name,url,username,password\nTwitter,https://twitter.com,handle,pw123\n")

    ok, res = csv_io.import_entries_from_csv(str(csv_path))
    assert ok
    assert res["entries"][0]["service"] == "Twitter"
    assert res["entries"][0]["password"] == "pw123"


def test_csv_export_rejects_empty(tmp_path):
    ok, err = csv_io.export_entries_to_csv([], str(tmp_path / "empty.csv"))
    assert not ok


def test_csv_import_missing_file_fails():
    ok, err = csv_io.import_entries_from_csv("/no/such/file.csv")
    assert not ok
