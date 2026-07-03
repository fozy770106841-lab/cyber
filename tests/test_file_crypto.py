"""
tests/test_file_crypto.py
============================
Unit tests for core/file_crypto.py.
"""
import os

from core import file_crypto as fc


def test_file_encrypt_decrypt_roundtrip(tmp_path):
    src = tmp_path / "secret.bin"
    src.write_bytes(os.urandom(200_000))

    enc_path = str(tmp_path / "secret.cmpf")
    ok, _ = fc.encrypt_file(str(src), enc_path, "FilePass123")
    assert ok

    out_dir = tmp_path / "out"
    ok, res = fc.decrypt_file(enc_path, str(out_dir), "FilePass123")
    assert ok
    assert (out_dir / "secret.bin").read_bytes() == src.read_bytes()


def test_file_decrypt_wrong_password_fails(tmp_path):
    src = tmp_path / "secret.bin"
    src.write_bytes(b"hello world")
    enc_path = str(tmp_path / "secret.cmpf")
    fc.encrypt_file(str(src), enc_path, "CorrectPW")

    ok, err = fc.decrypt_file(enc_path, str(tmp_path / "out2"), "WrongPW")
    assert not ok


def test_folder_encrypt_decrypt_roundtrip(tmp_path):
    folder = tmp_path / "myfolder"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.txt").write_text("hello A")
    (folder / "sub" / "b.txt").write_text("hello B" * 1000)

    enc_path = str(tmp_path / "myfolder.cmpf")
    ok, _ = fc.encrypt_folder(str(folder), enc_path, "FolderPW1")
    assert ok

    restored = tmp_path / "restored"
    ok, res = fc.decrypt_folder(enc_path, str(restored), "FolderPW1")
    assert ok
    assert (restored / "myfolder" / "a.txt").read_text() == "hello A"
    assert (restored / "myfolder" / "sub" / "b.txt").read_text() == "hello B" * 1000
