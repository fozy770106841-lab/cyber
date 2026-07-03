"""
tests/test_shredder.py
=========================
Unit tests for core/shredder.py.
"""
from core import shredder as sh


def test_shred_file_deletes_it(tmp_path):
    target = tmp_path / "to_delete.bin"
    target.write_bytes(b"sensitive" * 1000)
    ok, res = sh.shred_file(str(target), passes=3)
    assert ok
    assert not target.exists()


def test_shred_nonexistent_file_fails():
    ok, err = sh.shred_file("/path/that/does/not/exist.txt")
    assert not ok


def test_shred_folder_deletes_everything(tmp_path):
    folder = tmp_path / "shredme"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.txt").write_text("data")
    (folder / "sub" / "b.txt").write_text("more data")

    ok, res = sh.shred_folder(str(folder), passes=2)
    assert ok
    assert not folder.exists()
