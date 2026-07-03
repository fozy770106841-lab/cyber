"""
tests/test_vault_pdf_export.py
=================================
Unit tests for core/vault_pdf_export.py. Verifies not just that a PDF file
gets created, but that the password protection is REAL — i.e. the output
actually requires the correct password to open, using pypdf as an
independent reader (so we're not just trusting reportlab's own claims).
"""
import os

import pytest

from core.vault_pdf_export import export_entries_to_pdf

try:
    from pypdf import PdfReader
    PYPDF_AVAILABLE = True
except ImportError:
    PYPDF_AVAILABLE = False


SAMPLE_ENTRIES = [
    {"service": "amazon.com", "username": "shopper1", "password": "AmazonPW#1", "notes": "primary"},
    {"service": "netflix.com", "username": "viewer1", "password": "NetflixPW#2", "notes": ""},
]


def test_export_creates_file(tmp_path):
    out_path = str(tmp_path / "vault.pdf")
    ok, res = export_entries_to_pdf(SAMPLE_ENTRIES, out_path, pdf_password="OpenMe123")
    assert ok
    assert os.path.exists(out_path)
    assert res["entry_count"] == 2
    assert res["encrypted"] is True


def test_export_rejects_empty_entries(tmp_path):
    out_path = str(tmp_path / "empty.pdf")
    ok, err = export_entries_to_pdf([], out_path)
    assert not ok


def test_export_without_password_is_unencrypted(tmp_path):
    out_path = str(tmp_path / "plain.pdf")
    ok, res = export_entries_to_pdf(SAMPLE_ENTRIES, out_path, pdf_password=None)
    assert ok
    assert res["encrypted"] is False


@pytest.mark.skipif(not PYPDF_AVAILABLE, reason="pypdf not installed")
def test_password_protected_pdf_actually_requires_password(tmp_path):
    """The real test: does the PDF *actually* enforce the password, independently verified?"""
    out_path = str(tmp_path / "protected.pdf")
    ok, _ = export_entries_to_pdf(SAMPLE_ENTRIES, out_path, pdf_password="CorrectPW99")
    assert ok

    reader = PdfReader(out_path)
    assert reader.is_encrypted

    # Wrong password must NOT unlock it
    wrong_result = reader.decrypt("WrongPassword")
    assert wrong_result == 0  # pypdf returns 0 (PasswordType.NOT_DECRYPTED) on failure

    # Correct password must unlock it
    reader2 = PdfReader(out_path)
    correct_result = reader2.decrypt("CorrectPW99")
    assert correct_result != 0
    # and the content should actually be readable afterwards
    text = reader2.pages[0].extract_text()
    assert "amazon.com" in text or "netflix.com" in text


@pytest.mark.skipif(not PYPDF_AVAILABLE, reason="pypdf not installed")
def test_unencrypted_pdf_has_readable_content(tmp_path):
    out_path = str(tmp_path / "plain2.pdf")
    ok, _ = export_entries_to_pdf(SAMPLE_ENTRIES, out_path, pdf_password=None)
    assert ok

    reader = PdfReader(out_path)
    assert not reader.is_encrypted
    text = reader.pages[0].extract_text()
    assert "amazon.com" in text
    assert "AmazonPW#1" in text
