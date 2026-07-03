"""
tests/test_steganography.py
==============================
Unit tests for core/steganography.py.
"""
import pytest

try:
    from core import steganography as steg
    from PIL import Image
    PIL_OK = True
except ImportError:
    PIL_OK = False


@pytest.mark.skipif(not PIL_OK, reason="Pillow not installed")
def test_steganography_hide_reveal_text(tmp_path):
    cover = tmp_path / "cover.png"
    img = Image.new("RGB", (200, 200))
    img.putdata([(i % 256, (i * 2) % 256, (i * 3) % 256) for i in range(200 * 200)])
    img.save(cover)

    out_path = str(tmp_path / "stego.png")
    ok, _ = steg.hide_text(str(cover), "Secret message", out_path)
    assert ok

    ok2, msg = steg.reveal_text(out_path)
    assert ok2 and msg == "Secret message"


@pytest.mark.skipif(not PIL_OK, reason="Pillow not installed")
def test_steganography_password_protected(tmp_path):
    cover = tmp_path / "cover.png"
    img = Image.new("RGB", (200, 200))
    img.putdata([(i % 256, (i * 2) % 256, (i * 3) % 256) for i in range(200 * 200)])
    img.save(cover)

    out_path = str(tmp_path / "stego.png")
    steg.hide_text(str(cover), "Top secret", out_path, password="StegPW1")

    ok, err = steg.reveal_text(out_path, password="WrongPW")
    assert not ok

    ok2, msg = steg.reveal_text(out_path, password="StegPW1")
    assert ok2 and msg == "Top secret"
