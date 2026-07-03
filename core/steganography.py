"""
core/steganography.py
======================
LSB (Least Significant Bit) image steganography.
NO UI IMPORTS ALLOWED IN THIS FILE — pure logic, shared by desktop_ui,
mobile_ui, and the CLI.

HOW IT WORKS:
    Every pixel has 3 color channels (R, G, B), each an 8-bit value (0-255).
    Flipping just the LAST bit of a channel changes its value by at most 1
    (e.g. 200 -> 201), which is invisible to the human eye. We hide our
    secret data by overwriting that last bit of every channel, one bit at
    a time, walking through the image pixel-by-pixel.

WHY OUTPUT MUST BE PNG:
    JPEG (and other lossy formats) re-compress pixel data on save, which
    destroys the exact LSB values we just hid. So no matter what format
    the cover image was, the output is ALWAYS saved as lossless PNG.

EMBEDDED DATA LAYOUT (before being turned into bits):
    [4]  magic           b"CMS1"  — lets extraction detect "no hidden data"
    [4]  payload_len      uint32 BE
    [1]  encrypted_flag   0 = plain, 1 = AES-256-GCM encrypted
    [1]  mode_flag        0 = text message, 1 = file
    -- if encrypted_flag == 1, everything below is one encrypted blob: --
    [16] salt (PBKDF2)
    [4]  iterations
    [12] AES-GCM nonce
    [..] AES-GCM ciphertext (includes 16-byte tag)
    -- once decrypted (or directly, if not encrypted), the content is: --
    if mode_flag == 1 (file):
        [2] filename_len + [N] filename (utf-8) + [..] raw file bytes
    if mode_flag == 0 (text):
        [..] utf-8 text bytes
"""

from __future__ import annotations

import os
import struct
from typing import Optional, Tuple, Union

from core.ciphers import aes_gcm_decrypt_bytes, aes_gcm_encrypt_bytes, derive_key_pbkdf2

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

Result = Tuple[bool, Union[str, bytes, dict]]

STEG_MAGIC = b"CMS1"
HEADER_OVERHEAD_BYTES = len(STEG_MAGIC) + 4  # magic + payload_len


# ──────────────────────────────────────────────────────────────────────────
# INTERNAL HELPERS
# ──────────────────────────────────────────────────────────────────────────

def _require_pillow() -> Optional[str]:
    if not PIL_AVAILABLE:
        return "Pillow is required for steganography. Install it with: pip install Pillow"
    return None


def _unique_path(path: str) -> str:
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while True:
        candidate = f"{base} ({i}){ext}"
        if not os.path.exists(candidate):
            return candidate
        i += 1


def _to_bits(data: bytes) -> list:
    bits = []
    for byte in data:
        for i in range(7, -1, -1):  # MSB first, for a deterministic, simple format
            bits.append((byte >> i) & 1)
    return bits


def _from_bits(bits: list) -> bytes:
    out = bytearray()
    for i in range(0, len(bits), 8):
        chunk = bits[i:i + 8]
        byte = 0
        for b in chunk:
            byte = (byte << 1) | b
        out.append(byte)
    return bytes(out)


def _bit_generator(pixels):
    for (r, g, b) in pixels:
        yield r & 1
        yield g & 1
        yield b & 1


def _encrypt_payload(data: bytes, password: str) -> Tuple[bool, bytes]:
    ok, derived = derive_key_pbkdf2(password)
    if not ok:
        return False, derived
    key, salt, iterations = derived["key"], derived["salt"], derived["iterations"]
    ok2, enc = aes_gcm_encrypt_bytes(data, key)
    if not ok2:
        return False, enc
    blob = salt + struct.pack(">I", iterations) + enc["nonce"] + enc["ciphertext"]
    return True, blob


def _decrypt_payload(blob: bytes, password: str) -> Tuple[bool, bytes]:
    if len(blob) < 16 + 4 + 12:
        return False, "Encrypted payload is too short or corrupted."
    salt, rest = blob[:16], blob[16:]
    (iterations,) = struct.unpack(">I", rest[:4])
    nonce, ciphertext = rest[4:16], rest[16:]
    ok, derived = derive_key_pbkdf2(password, salt=salt, iterations=iterations)
    if not ok:
        return False, derived
    return aes_gcm_decrypt_bytes(ciphertext, derived["key"], nonce)


# ──────────────────────────────────────────────────────────────────────────
# LOW-LEVEL LSB ENGINE
# ──────────────────────────────────────────────────────────────────────────

def get_capacity(image_path: str) -> Result:
    """Returns how many bytes of hidden data a given cover image can hold."""
    err = _require_pillow()
    if err:
        return False, err
    try:
        img = Image.open(image_path)
        w, h = img.size
        capacity_bits = w * h * 3
        capacity_bytes = max(capacity_bits // 8 - HEADER_OVERHEAD_BYTES, 0)
        return True, {"width": w, "height": h, "capacity_bytes": capacity_bytes}
    except Exception as e:
        return False, f"Failed to read image: {e}"


def _embed_payload(image_path: str, payload: bytes, output_path: str) -> Result:
    err = _require_pillow()
    if err:
        return False, err
    try:
        if not os.path.isfile(image_path):
            return False, f"Cover image not found: {image_path}"

        img = Image.open(image_path).convert("RGB")
        w, h = img.size
        capacity_bits = w * h * 3

        message = STEG_MAGIC + struct.pack(">I", len(payload)) + payload
        bits = _to_bits(message)

        if len(bits) > capacity_bits:
            max_bytes = max(capacity_bits // 8 - HEADER_OVERHEAD_BYTES, 0)
            return False, (
                f"This image is too small to hide that much data. "
                f"Max capacity for this image: ~{max_bytes} bytes "
                f"(you tried to hide {len(payload)} bytes)."
            )

        pixels = list(img.getdata())
        total_bits = len(bits)
        bit_idx = 0
        new_pixels = []
        for (r, g, b) in pixels:
            if bit_idx < total_bits:
                r = (r & 0xFE) | bits[bit_idx]
                bit_idx += 1
            if bit_idx < total_bits:
                g = (g & 0xFE) | bits[bit_idx]
                bit_idx += 1
            if bit_idx < total_bits:
                b = (b & 0xFE) | bits[bit_idx]
                bit_idx += 1
            new_pixels.append((r, g, b))
        img.putdata(new_pixels)

        # Force a lossless PNG output regardless of the requested extension —
        # any lossy format would destroy the hidden LSBs on save.
        root, _ext = os.path.splitext(output_path)
        output_path = root + ".png"
        img.save(output_path, format="PNG")

        return True, {"output_path": output_path, "bytes_hidden": len(payload)}
    except Exception as e:
        return False, f"Failed to hide data in image: {e}"


def _extract_payload(image_path: str) -> Result:
    err = _require_pillow()
    if err:
        return False, err
    try:
        if not os.path.isfile(image_path):
            return False, f"Image not found: {image_path}"

        img = Image.open(image_path).convert("RGB")
        gen = _bit_generator(img.getdata())

        try:
            header_bits = [next(gen) for _ in range(64)]  # 4 magic + 4 length bytes
        except StopIteration:
            return False, "This image is too small to contain valid hidden data."

        header_bytes = _from_bits(header_bits)
        magic, length = header_bytes[:4], struct.unpack(">I", header_bytes[4:8])[0]

        if magic != STEG_MAGIC:
            return False, "No hidden data found in this image (or it wasn't created by CipherMaster Pro)."

        try:
            payload_bits = [next(gen) for _ in range(length * 8)]
        except StopIteration:
            return False, "Hidden data is truncated — the image may have been edited, resized, or recompressed."

        return True, _from_bits(payload_bits)
    except Exception as e:
        return False, f"Failed to extract hidden data: {e}"


# ──────────────────────────────────────────────────────────────────────────
# PUBLIC API — TEXT
# ──────────────────────────────────────────────────────────────────────────

def hide_text(image_path: str, secret_text: str, output_path: str, password: Optional[str] = None) -> Result:
    try:
        content_bytes = secret_text.encode("utf-8")
        encrypted_flag = 0
        if password:
            ok, blob = _encrypt_payload(content_bytes, password)
            if not ok:
                return False, blob
            content_bytes, encrypted_flag = blob, 1

        payload = struct.pack(">BB", encrypted_flag, 0) + content_bytes  # mode 0 = text
        return _embed_payload(image_path, payload, output_path)
    except Exception as e:
        return False, f"hide_text failed: {e}"


def reveal_text(image_path: str, password: Optional[str] = None) -> Result:
    ok, payload = _extract_payload(image_path)
    if not ok:
        return False, payload
    try:
        encrypted_flag, mode_flag = struct.unpack(">BB", payload[:2])
        content_bytes = payload[2:]

        if mode_flag != 0:
            return False, "The hidden data in this image is a FILE, not text. Use reveal_file() instead."

        if encrypted_flag:
            if not password:
                return False, "This hidden message is password-protected. Please provide the password."
            ok2, plain = _decrypt_payload(content_bytes, password)
            if not ok2:
                return False, "Wrong password, or the image's hidden data is corrupted."
            content_bytes = plain

        return True, content_bytes.decode("utf-8")
    except Exception as e:
        return False, f"reveal_text failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# PUBLIC API — FILES
# ──────────────────────────────────────────────────────────────────────────

def hide_file(image_path: str, secret_file_path: str, output_path: str, password: Optional[str] = None) -> Result:
    try:
        if not os.path.isfile(secret_file_path):
            return False, f"Secret file not found: {secret_file_path}"

        with open(secret_file_path, "rb") as f:
            file_bytes = f.read()

        filename_bytes = os.path.basename(secret_file_path).encode("utf-8")
        content_bytes = struct.pack(">H", len(filename_bytes)) + filename_bytes + file_bytes

        encrypted_flag = 0
        if password:
            ok, blob = _encrypt_payload(content_bytes, password)
            if not ok:
                return False, blob
            content_bytes, encrypted_flag = blob, 1

        payload = struct.pack(">BB", encrypted_flag, 1) + content_bytes  # mode 1 = file
        return _embed_payload(image_path, payload, output_path)
    except Exception as e:
        return False, f"hide_file failed: {e}"


def reveal_file(image_path: str, output_dir: str, password: Optional[str] = None, overwrite: bool = False) -> Result:
    ok, payload = _extract_payload(image_path)
    if not ok:
        return False, payload
    try:
        encrypted_flag, mode_flag = struct.unpack(">BB", payload[:2])
        content_bytes = payload[2:]

        if mode_flag != 1:
            return False, "The hidden data in this image is TEXT, not a file. Use reveal_text() instead."

        if encrypted_flag:
            if not password:
                return False, "This hidden file is password-protected. Please provide the password."
            ok2, plain = _decrypt_payload(content_bytes, password)
            if not ok2:
                return False, "Wrong password, or the image's hidden data is corrupted."
            content_bytes = plain

        (fname_len,) = struct.unpack(">H", content_bytes[:2])
        filename = content_bytes[2:2 + fname_len].decode("utf-8")
        file_data = content_bytes[2 + fname_len:]

        os.makedirs(output_dir, exist_ok=True)
        target = os.path.join(output_dir, filename)
        if not overwrite:
            target = _unique_path(target)

        with open(target, "wb") as f:
            f.write(file_data)

        return True, {"output_path": target, "original_filename": filename}
    except Exception as e:
        return False, f"reveal_file failed: {e}"


def reveal_auto(
    image_path: str,
    output_dir: Optional[str] = None,
    password: Optional[str] = None,
    overwrite: bool = False,
) -> Result:
    """
    Convenience wrapper for UIs that don't want to ask the user up front
    whether the hidden data is text or a file — it reads the embedded
    mode flag and dispatches automatically.

    Returns on success:
        {"type": "text", "text": str}
        or
        {"type": "file", "output_path": str, "original_filename": str}
    """
    ok, payload = _extract_payload(image_path)
    if not ok:
        return False, payload
    try:
        encrypted_flag, mode_flag = struct.unpack(">BB", payload[:2])
        content_bytes = payload[2:]

        if encrypted_flag:
            if not password:
                return False, "This hidden data is password-protected. Please provide the password."
            ok2, plain = _decrypt_payload(content_bytes, password)
            if not ok2:
                return False, "Wrong password, or the image's hidden data is corrupted."
            content_bytes = plain

        if mode_flag == 0:
            return True, {"type": "text", "text": content_bytes.decode("utf-8")}

        (fname_len,) = struct.unpack(">H", content_bytes[:2])
        filename = content_bytes[2:2 + fname_len].decode("utf-8")
        file_data = content_bytes[2 + fname_len:]

        if not output_dir:
            return False, "An output directory is required to save the hidden file."

        os.makedirs(output_dir, exist_ok=True)
        target = os.path.join(output_dir, filename)
        if not overwrite:
            target = _unique_path(target)
        with open(target, "wb") as f:
            f.write(file_data)

        return True, {"type": "file", "output_path": target, "original_filename": filename}
    except Exception as e:
        return False, f"reveal_auto failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# ASYNC WRAPPERS — keep the UI thread responsive on large images/files
# ──────────────────────────────────────────────────────────────────────────

import threading
from typing import Callable

OnComplete = Optional[Callable[[bool, Union[str, dict]], None]]


def _run_async(target_fn: Callable[[], Result], on_complete: OnComplete) -> threading.Thread:
    def _worker():
        ok, result = target_fn()
        if on_complete is not None:
            try:
                on_complete(ok, result)
            except Exception:
                pass

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return thread


def hide_text_async(image_path, secret_text, output_path, password=None, on_complete: OnComplete = None) -> threading.Thread:
    return _run_async(lambda: hide_text(image_path, secret_text, output_path, password), on_complete)


def reveal_text_async(image_path, password=None, on_complete: OnComplete = None) -> threading.Thread:
    return _run_async(lambda: reveal_text(image_path, password), on_complete)


def hide_file_async(image_path, secret_file_path, output_path, password=None, on_complete: OnComplete = None) -> threading.Thread:
    return _run_async(lambda: hide_file(image_path, secret_file_path, output_path, password), on_complete)


def reveal_file_async(image_path, output_dir, password=None, overwrite=False, on_complete: OnComplete = None) -> threading.Thread:
    return _run_async(lambda: reveal_file(image_path, output_dir, password, overwrite), on_complete)


def reveal_auto_async(image_path, output_dir=None, password=None, overwrite=False, on_complete: OnComplete = None) -> threading.Thread:
    return _run_async(lambda: reveal_auto(image_path, output_dir, password, overwrite), on_complete)
