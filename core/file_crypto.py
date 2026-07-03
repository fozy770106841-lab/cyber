"""
core/file_crypto.py
====================
Chunk-based File/Folder Encryptor (AES-256-GCM).
NO UI IMPORTS ALLOWED IN THIS FILE — pure logic, shared identically by
desktop_ui and mobile_ui (and the CLI demo in main.py).

WHY CHUNKING?
    Loading a multi-GB video/zip into RAM to encrypt it in one call would
    exhaust memory. Instead we stream the file in DEFAULT_CHUNK_SIZE (64KB)
    pieces, encrypting each piece independently with its own random 12-byte
    nonce (AES-GCM nonces must never repeat under the same key — chunking
    with a fresh nonce per chunk keeps that guarantee regardless of file size).

ENCRYPTED FILE FORMAT (".cmpf" — CipherMaster Pro File):
    [4]  magic         b"CMPF"
    [1]  version       currently 1
    [1]  is_folder      0 = single file, 1 = folder (zipped before encryption)
    [16] salt           PBKDF2 salt
    [4]  iterations     PBKDF2 iteration count (big-endian uint32)
    [4]  chunk_size     informational only, chunks are self-describing
    [2]  name_len       length of the original filename (big-endian uint16)
    [N]  name           original filename/foldername, utf-8
    -- then repeated until EOF --
    [12] nonce
    [4]  ct_len         ciphertext length incl. 16-byte GCM tag (uint32 BE)
    [ct_len] ciphertext

FOLDER SUPPORT:
    A folder is first zipped (preserving its directory structure), then the
    resulting zip is run through the exact same streaming encryptor as a
    single file, with is_folder=1 so decrypt_folder() knows to unzip it
    back out afterwards.

ASYNC EXECUTION:
    Per the spec, heavy tasks must never freeze the UI. encrypt_file_async /
    decrypt_file_async / encrypt_folder_async / decrypt_folder_async run the
    blocking work on a daemon thread and hand the (success, result) tuple to
    your on_complete callback. NOTE: if your UI framework requires updates
    to happen on the main thread (true for CustomTkinter/Tkinter), marshal
    on_complete back to the main thread yourself (e.g. via `.after(0, ...)`)
    — this module has no UI imports, so it cannot do that for you.
"""

from __future__ import annotations

import os
import shutil
import struct
import tempfile
import threading
import zipfile
from typing import Callable, Optional, Tuple, Union

from core.ciphers import aes_gcm_decrypt_bytes, aes_gcm_encrypt_bytes, derive_key_pbkdf2

Result = Tuple[bool, Union[str, dict]]
ProgressCallback = Optional[Callable[[int, int], None]]

MAGIC = b"CMPF"
VERSION = 1
DEFAULT_CHUNK_SIZE = 64 * 1024  # 64KB, per spec


# ──────────────────────────────────────────────────────────────────────────
# INTERNAL HELPERS
# ──────────────────────────────────────────────────────────────────────────

def _safe_progress(callback: ProgressCallback, done: int, total: int) -> None:
    """Never let a buggy UI progress callback crash the encryption pipeline."""
    if callback is None:
        return
    try:
        callback(done, total)
    except Exception:
        pass


def _unique_path(path: str) -> str:
    """Returns `path` unchanged if free, otherwise 'name (1).ext', 'name (2).ext', ..."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while True:
        candidate = f"{base} ({i}){ext}"
        if not os.path.exists(candidate):
            return candidate
        i += 1


def _cleanup_partial(path: str) -> None:
    """Best-effort removal of a partially-written output file after a failure."""
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


# ──────────────────────────────────────────────────────────────────────────
# LOW-LEVEL STREAMING ENCRYPT / DECRYPT (shared by file and folder APIs)
# ──────────────────────────────────────────────────────────────────────────

def encrypt_file_streaming(
    input_path: str,
    output_path: str,
    password: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    is_folder: bool = False,
    display_name: Optional[str] = None,
    progress_callback: ProgressCallback = None,
) -> Result:
    """Low-level: encrypts ANY file at input_path into a .cmpf container at output_path."""
    try:
        if not os.path.isfile(input_path):
            return False, f"Input file not found: {input_path}"

        ok, derived = derive_key_pbkdf2(password)
        if not ok:
            return False, derived
        key, salt, iterations = derived["key"], derived["salt"], derived["iterations"]

        name = display_name or os.path.basename(input_path)
        name_bytes = name.encode("utf-8")
        total_bytes = os.path.getsize(input_path) or 1
        bytes_done = 0

        with open(input_path, "rb") as f_in, open(output_path, "wb") as f_out:
            f_out.write(MAGIC)
            f_out.write(struct.pack(">B", VERSION))
            f_out.write(struct.pack(">B", 1 if is_folder else 0))
            f_out.write(salt)
            f_out.write(struct.pack(">I", iterations))
            f_out.write(struct.pack(">I", chunk_size))
            f_out.write(struct.pack(">H", len(name_bytes)))
            f_out.write(name_bytes)

            while True:
                plaintext_chunk = f_in.read(chunk_size)
                if not plaintext_chunk:
                    break

                ok_chunk, payload = aes_gcm_encrypt_bytes(plaintext_chunk, key)
                if not ok_chunk:
                    _cleanup_partial(output_path)
                    return False, payload

                nonce, ciphertext = payload["nonce"], payload["ciphertext"]
                f_out.write(nonce)
                f_out.write(struct.pack(">I", len(ciphertext)))
                f_out.write(ciphertext)

                bytes_done += len(plaintext_chunk)
                _safe_progress(progress_callback, min(bytes_done, total_bytes), total_bytes)

        return True, {"output_path": output_path, "original_filename": name, "is_folder": is_folder}

    except Exception as e:
        _cleanup_partial(output_path)
        return False, f"File encryption failed: {e}"


def decrypt_file_streaming(
    input_path: str,
    output_path: str,
    password: str,
    progress_callback: ProgressCallback = None,
) -> Result:
    """Low-level: decrypts a .cmpf container at input_path into a raw file at output_path."""
    try:
        if not os.path.isfile(input_path):
            return False, f"Input file not found: {input_path}"

        total_bytes = os.path.getsize(input_path) or 1
        bytes_done = 0

        with open(input_path, "rb") as f_in:
            magic = f_in.read(4)
            if magic != MAGIC:
                return False, "Not a valid CipherMaster Pro encrypted file (bad header)."

            (version,) = struct.unpack(">B", f_in.read(1))
            if version > VERSION:
                return False, f"This file was encrypted with a newer, unsupported format (v{version})."

            (is_folder_flag,) = struct.unpack(">B", f_in.read(1))
            is_folder = bool(is_folder_flag)

            salt = f_in.read(16)
            (iterations,) = struct.unpack(">I", f_in.read(4))
            (_chunk_size,) = struct.unpack(">I", f_in.read(4))  # informational only
            (name_len,) = struct.unpack(">H", f_in.read(2))
            original_filename = f_in.read(name_len).decode("utf-8")

            ok, derived = derive_key_pbkdf2(password, salt=salt, iterations=iterations)
            if not ok:
                return False, derived
            key = derived["key"]

            bytes_done += 4 + 1 + 1 + 16 + 4 + 4 + 2 + name_len

            with open(output_path, "wb") as f_out:
                while True:
                    nonce = f_in.read(12)
                    if len(nonce) == 0:
                        break  # clean end of file
                    if len(nonce) != 12:
                        _cleanup_partial(output_path)
                        return False, "Corrupted file: truncated nonce field."

                    len_bytes = f_in.read(4)
                    if len(len_bytes) != 4:
                        _cleanup_partial(output_path)
                        return False, "Corrupted file: truncated length field."
                    (ct_len,) = struct.unpack(">I", len_bytes)

                    ciphertext = f_in.read(ct_len)
                    if len(ciphertext) != ct_len:
                        _cleanup_partial(output_path)
                        return False, "Corrupted file: truncated chunk data."

                    ok_chunk, plaintext_chunk = aes_gcm_decrypt_bytes(ciphertext, key, nonce)
                    if not ok_chunk:
                        _cleanup_partial(output_path)
                        return False, "Decryption failed: wrong password or corrupted/tampered file."

                    f_out.write(plaintext_chunk)
                    bytes_done += 12 + 4 + ct_len
                    _safe_progress(progress_callback, min(bytes_done, total_bytes), total_bytes)

        return True, {
            "output_path": output_path,
            "original_filename": original_filename,
            "is_folder": is_folder,
        }

    except Exception as e:
        _cleanup_partial(output_path)
        return False, f"File decryption failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# PUBLIC FILE API
# ──────────────────────────────────────────────────────────────────────────

def encrypt_file(
    input_path: str,
    output_path: str,
    password: str,
    progress_callback: ProgressCallback = None,
) -> Result:
    """Encrypts a single file. output_path should end in '.cmpf' by convention."""
    return encrypt_file_streaming(
        input_path, output_path, password,
        is_folder=False, display_name=os.path.basename(input_path),
        progress_callback=progress_callback,
    )


def decrypt_file(
    input_path: str,
    output_dir: str,
    password: str,
    progress_callback: ProgressCallback = None,
    overwrite: bool = False,
) -> Result:
    """
    Decrypts a .cmpf file back into output_dir, restoring its original
    filename automatically (read from the encrypted header).
    """
    try:
        os.makedirs(output_dir, exist_ok=True)
        # Peek the header first so we know the target filename before writing.
        peek_ok, peek_result = _peek_header(input_path)
        if not peek_ok:
            return False, peek_result
        if peek_result["is_folder"]:
            return False, (
                "This file was encrypted as a FOLDER, not a single file. "
                "Use decrypt_folder() instead."
            )

        target = os.path.join(output_dir, peek_result["original_filename"])
        if not overwrite:
            target = _unique_path(target)

        return decrypt_file_streaming(input_path, target, password, progress_callback)
    except Exception as e:
        return False, f"File decryption failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# PUBLIC FOLDER API (zip-then-encrypt / decrypt-then-unzip)
# ──────────────────────────────────────────────────────────────────────────

def _zip_directory(folder_path: str, zip_path: str, progress_callback: ProgressCallback = None) -> Result:
    try:
        folder_path = os.path.abspath(folder_path.rstrip("/\\"))
        if not os.path.isdir(folder_path):
            return False, f"Folder not found: {folder_path}"

        file_list = []
        for root, _dirs, files in os.walk(folder_path):
            for fname in files:
                file_list.append(os.path.join(root, fname))

        total = len(file_list) or 1
        parent_dir = os.path.dirname(folder_path)

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for i, full_path in enumerate(file_list, start=1):
                arcname = os.path.relpath(full_path, parent_dir)  # keeps the top folder name inside the zip
                zf.write(full_path, arcname)
                _safe_progress(progress_callback, i, total)

        return True, zip_path
    except Exception as e:
        return False, f"Failed to package folder for encryption: {e}"


def encrypt_folder(
    folder_path: str,
    output_path: str,
    password: str,
    progress_callback: ProgressCallback = None,
) -> Result:
    """Zips folder_path, then encrypts the zip into output_path ('.cmpf')."""
    folder_path = folder_path.rstrip("/\\")
    folder_name = os.path.basename(folder_path)
    temp_zip_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            temp_zip_path = tmp.name

        # Packaging counts as the first ~half of progress, encryption the second half.
        ok, result = _zip_directory(
            folder_path, temp_zip_path,
            progress_callback=lambda done, total: _safe_progress(
                progress_callback, int(done / total * 50), 100
            ),
        )
        if not ok:
            return False, result

        ok2, result2 = encrypt_file_streaming(
            temp_zip_path, output_path, password,
            is_folder=True, display_name=folder_name,
            progress_callback=lambda done, total: _safe_progress(
                progress_callback, 50 + int(done / total * 50), 100
            ),
        )
        return ok2, result2

    except Exception as e:
        return False, f"Folder encryption failed: {e}"
    finally:
        if temp_zip_path and os.path.exists(temp_zip_path):
            try:
                os.remove(temp_zip_path)
            except Exception:
                pass


def decrypt_folder(
    input_path: str,
    output_dir: str,
    password: str,
    progress_callback: ProgressCallback = None,
    overwrite: bool = False,
) -> Result:
    """Decrypts a .cmpf container that holds a zipped folder, then unzips it into output_dir."""
    temp_zip_path = None
    try:
        peek_ok, peek_result = _peek_header(input_path)
        if not peek_ok:
            return False, peek_result
        if not peek_result["is_folder"]:
            return False, (
                "This file was encrypted as a single FILE, not a folder. "
                "Use decrypt_file() instead."
            )

        target_folder = os.path.join(output_dir, peek_result["original_filename"])
        if os.path.exists(target_folder) and not overwrite:
            return False, (
                f"A folder named '{peek_result['original_filename']}' already exists in "
                f"the destination. Choose another destination or enable overwrite."
            )

        os.makedirs(output_dir, exist_ok=True)
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            temp_zip_path = tmp.name

        ok, result = decrypt_file_streaming(
            input_path, temp_zip_path, password,
            progress_callback=lambda done, total: _safe_progress(
                progress_callback, int(done / total * 50), 100
            ),
        )
        if not ok:
            return False, result

        try:
            with zipfile.ZipFile(temp_zip_path, "r") as zf:
                zf.extractall(output_dir)
        except Exception as e:
            return False, f"Failed to unpack decrypted folder: {e}"

        _safe_progress(progress_callback, 100, 100)
        return True, {"output_path": target_folder, "original_filename": result["original_filename"], "is_folder": True}

    except Exception as e:
        return False, f"Folder decryption failed: {e}"
    finally:
        if temp_zip_path and os.path.exists(temp_zip_path):
            try:
                os.remove(temp_zip_path)
            except Exception:
                pass


def _peek_header(input_path: str) -> Result:
    """Reads just enough of a .cmpf file to learn its metadata, without decrypting any data."""
    try:
        with open(input_path, "rb") as f:
            magic = f.read(4)
            if magic != MAGIC:
                return False, "Not a valid CipherMaster Pro encrypted file (bad header)."
            (version,) = struct.unpack(">B", f.read(1))
            if version > VERSION:
                return False, f"This file was encrypted with a newer, unsupported format (v{version})."
            (is_folder_flag,) = struct.unpack(">B", f.read(1))
            f.read(16)  # salt, not needed for the peek
            f.read(4)   # iterations, not needed for the peek
            f.read(4)   # chunk_size, informational
            (name_len,) = struct.unpack(">H", f.read(2))
            name = f.read(name_len).decode("utf-8")
        return True, {"is_folder": bool(is_folder_flag), "original_filename": name}
    except Exception as e:
        return False, f"Failed to read file header: {e}"


# ──────────────────────────────────────────────────────────────────────────
# ASYNC WRAPPERS — run the blocking work off the UI thread
# ──────────────────────────────────────────────────────────────────────────

OnComplete = Optional[Callable[[bool, Union[str, dict]], None]]


def _run_async(target_fn: Callable[[], Result], on_complete: OnComplete) -> threading.Thread:
    def _worker():
        ok, result = target_fn()
        if on_complete is not None:
            try:
                on_complete(ok, result)
            except Exception:
                pass  # a broken UI callback must never take down the worker thread

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return thread


def encrypt_file_async(input_path, output_path, password, on_complete: OnComplete = None,
                        on_progress: ProgressCallback = None, chunk_size: int = DEFAULT_CHUNK_SIZE) -> threading.Thread:
    return _run_async(
        lambda: encrypt_file_streaming(input_path, output_path, password, chunk_size=chunk_size,
                                        is_folder=False, display_name=os.path.basename(input_path),
                                        progress_callback=on_progress),
        on_complete,
    )


def decrypt_file_async(input_path, output_dir, password, on_complete: OnComplete = None,
                        on_progress: ProgressCallback = None, overwrite: bool = False) -> threading.Thread:
    return _run_async(
        lambda: decrypt_file(input_path, output_dir, password, progress_callback=on_progress, overwrite=overwrite),
        on_complete,
    )


def encrypt_folder_async(folder_path, output_path, password, on_complete: OnComplete = None,
                          on_progress: ProgressCallback = None) -> threading.Thread:
    return _run_async(
        lambda: encrypt_folder(folder_path, output_path, password, progress_callback=on_progress),
        on_complete,
    )


def decrypt_folder_async(input_path, output_dir, password, on_complete: OnComplete = None,
                          on_progress: ProgressCallback = None, overwrite: bool = False) -> threading.Thread:
    return _run_async(
        lambda: decrypt_folder(input_path, output_dir, password, progress_callback=on_progress, overwrite=overwrite),
        on_complete,
    )
