"""
core/shredder.py
=================
7-Pass Secure File Deletion (DoD 5220.22-M style).
NO UI IMPORTS ALLOWED IN THIS FILE — pure logic, shared by desktop_ui,
mobile_ui, and the CLI.

WHY 7 PASSES?
    Simply calling os.remove() only deletes the directory ENTRY — the
    actual bytes usually stay on disk until something else overwrites
    them, which is how undelete tools recover "deleted" files. Before
    deleting, we overwrite the file's contents in place several times
    with different bit patterns, so any later forensic recovery attempt
    finds only garbage. The default 7-pass sequence used here is the
    common DoD 5220.22-M-style pattern:

        Pass 1: 0x00 (all zero bits)
        Pass 2: 0xFF (all one bits)
        Pass 3: random bytes
        Pass 4: 0x00
        Pass 5: 0xFF
        Pass 6: random bytes
        Pass 7: random bytes (final verification pass)

    After the last pass, the file is renamed to a random name (to scrub
    its filename from directory/journal metadata) and then deleted.

CAVEAT (documented honestly, not hidden):
    On modern SSDs with wear-leveling/TRIM, and on copy-on-write or
    journaling filesystems, "overwrite in place" guarantees are weaker
    than on classic spinning HDDs — the physical cells holding the old
    data may not be the ones the OS lets us overwrite. This module still
    follows the DoD-style procedure faithfully (and is good practice/the
    correct approach on traditional storage), but cannot make absolute
    guarantees on every modern storage medium. Full-disk encryption is
    the more reliable defense on SSDs.
"""

from __future__ import annotations

import os
import secrets
import threading
from typing import Callable, List, Optional, Tuple, Union

Result = Tuple[bool, Union[str, dict]]
ProgressCallback = Optional[Callable[[int, int], None]]

DEFAULT_PASSES = 7
DEFAULT_CHUNK_SIZE = 64 * 1024  # 64KB, same convention as file_crypto.py


# ──────────────────────────────────────────────────────────────────────────
# INTERNAL HELPERS
# ──────────────────────────────────────────────────────────────────────────

def _safe_progress(callback: ProgressCallback, done: int, total: int) -> None:
    if callback is None:
        return
    try:
        callback(done, total)
    except Exception:
        pass


def _pass_patterns(passes: int) -> List[str]:
    """Builds the per-pass pattern sequence: cycles zero/one/random, last pass always random."""
    cycle = ["zero", "one", "random"]
    patterns = [cycle[i % 3] for i in range(passes)]
    if patterns:
        patterns[-1] = "random"  # always end on a random pass for best assurance
    return patterns


def _rename_to_random(path: str) -> str:
    """Scrubs the filename before deletion. Falls back to the original path if renaming fails."""
    try:
        directory = os.path.dirname(path)
        new_path = os.path.join(directory, secrets.token_hex(8))
        os.rename(path, new_path)
        return new_path
    except Exception:
        return path


def _overwrite_file(
    path: str,
    passes: int,
    chunk_size: int,
    progress_callback: ProgressCallback = None,
) -> Result:
    """Does ONLY the multi-pass overwrite — no rename, no delete. Kept separate so it's independently testable."""
    try:
        size = os.path.getsize(path)
        if size == 0:
            return True, {"bytes_wiped": 0}

        patterns = _pass_patterns(passes)
        total_work = size * passes
        done = 0

        with open(path, "r+b") as f:
            for pattern in patterns:
                f.seek(0)
                remaining = size
                while remaining > 0:
                    write_size = min(chunk_size, remaining)
                    if pattern == "zero":
                        buf = b"\x00" * write_size
                    elif pattern == "one":
                        buf = b"\xFF" * write_size
                    else:
                        buf = os.urandom(write_size)
                    f.write(buf)
                    remaining -= write_size
                    done += write_size
                    _safe_progress(progress_callback, done, total_work)
                f.flush()
                os.fsync(f.fileno())

        return True, {"bytes_wiped": size}
    except Exception as e:
        return False, f"Overwrite failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# PUBLIC API — FILE
# ──────────────────────────────────────────────────────────────────────────

def shred_file(
    path: str,
    passes: int = DEFAULT_PASSES,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    progress_callback: ProgressCallback = None,
) -> Result:
    """Overwrites `path` `passes` times, scrubs its filename, then permanently deletes it."""
    try:
        if not os.path.isfile(path):
            return False, f"File not found: {path}"
        if passes < 1:
            return False, "Number of passes must be at least 1."

        ok, overwrite_result = _overwrite_file(path, passes, chunk_size, progress_callback)
        if not ok:
            return False, overwrite_result

        renamed_path = _rename_to_random(path)
        os.remove(renamed_path)

        return True, {"path": path, "passes": passes, "bytes_wiped": overwrite_result["bytes_wiped"]}
    except Exception as e:
        return False, f"Shredding failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# PUBLIC API — FOLDER (recursively shreds every file, then removes empty dirs)
# ──────────────────────────────────────────────────────────────────────────

def shred_folder(
    path: str,
    passes: int = DEFAULT_PASSES,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    progress_callback: ProgressCallback = None,
) -> Result:
    try:
        path = path.rstrip("/\\")
        if not os.path.isdir(path):
            return False, f"Folder not found: {path}"
        if passes < 1:
            return False, "Number of passes must be at least 1."

        all_files = []
        for root, _dirs, files in os.walk(path):
            for fname in files:
                all_files.append(os.path.join(root, fname))

        total_bytes = sum(os.path.getsize(f) for f in all_files)
        overall_total = max(total_bytes * passes, 1)
        cumulative_done = 0
        shredded_count = 0

        for file_path in all_files:
            file_size = os.path.getsize(file_path)
            file_total = file_size * passes

            def relay(done, _total, base=cumulative_done):
                _safe_progress(progress_callback, base + done, overall_total)

            ok, result = shred_file(file_path, passes, chunk_size, progress_callback=relay if file_size else None)
            if not ok:
                return False, f"Failed while shredding '{file_path}': {result}"

            cumulative_done += file_total
            shredded_count += 1

        # Remove now-empty directories, deepest first, then the root folder itself.
        for root, dirs, _files in os.walk(path, topdown=False):
            for d in dirs:
                try:
                    os.rmdir(os.path.join(root, d))
                except OSError:
                    pass  # not empty for some reason — leave it rather than crash
        try:
            os.rmdir(path)
        except OSError:
            pass

        _safe_progress(progress_callback, overall_total, overall_total)
        return True, {"path": path, "files_shredded": shredded_count, "passes": passes, "bytes_wiped": total_bytes}
    except Exception as e:
        return False, f"Folder shredding failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# CONVENIENCE DISPATCHER — let the UI use one "Shred" button for either type
# ──────────────────────────────────────────────────────────────────────────

def shred_path(
    path: str,
    passes: int = DEFAULT_PASSES,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    progress_callback: ProgressCallback = None,
) -> Result:
    if os.path.isdir(path):
        return shred_folder(path, passes, chunk_size, progress_callback)
    if os.path.isfile(path):
        return shred_file(path, passes, chunk_size, progress_callback)
    return False, f"Path not found: {path}"


# ──────────────────────────────────────────────────────────────────────────
# ASYNC WRAPPERS — shredding large files/folders must never freeze the UI
# ──────────────────────────────────────────────────────────────────────────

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


def shred_file_async(path, passes=DEFAULT_PASSES, on_complete: OnComplete = None,
                      on_progress: ProgressCallback = None) -> threading.Thread:
    return _run_async(lambda: shred_file(path, passes, progress_callback=on_progress), on_complete)


def shred_folder_async(path, passes=DEFAULT_PASSES, on_complete: OnComplete = None,
                        on_progress: ProgressCallback = None) -> threading.Thread:
    return _run_async(lambda: shred_folder(path, passes, progress_callback=on_progress), on_complete)


def shred_path_async(path, passes=DEFAULT_PASSES, on_complete: OnComplete = None,
                      on_progress: ProgressCallback = None) -> threading.Thread:
    return _run_async(lambda: shred_path(path, passes, progress_callback=on_progress), on_complete)
