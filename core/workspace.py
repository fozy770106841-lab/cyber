"""
core/workspace.py
====================
An in-app file workspace. Previously every screen (File Encryptor,
Steganography) relied entirely on OS file pickers for BOTH input and
output — meaning after encrypting something, the user had to go hunting
through their filesystem to find the result and remember where it went.

This module gives the app its own managed folder structure so the whole
encrypt -> decrypt (or hide -> reveal) round-trip can happen entirely
in-app: import a file once, then every subsequent step works off of and
saves back into the workspace, with the UI listing what's there instead
of asking the user to browse for it again.

WORKSPACE LAYOUT (under ~/.ciphermaster_pro/workspace/):
    originals/       files imported in, ready to encrypt or hide data in
    encrypted/       .cmpf output from the File/Folder Encryptor
    decrypted/       output from decrypting a .cmpf file
    stego_images/    .png output from hiding data in an image
    revealed/        output from revealing data out of a stego image

NO UI IMPORTS.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from typing import List, Tuple, Union

Result = Tuple[bool, Union[str, dict, list]]

WORKSPACE_ROOT = os.path.join(os.path.expanduser("~"), ".ciphermaster_pro", "workspace")

CATEGORIES = ["originals", "encrypted", "decrypted", "stego_images", "revealed"]


def _category_dir(category: str) -> str:
    if category not in CATEGORIES:
        raise ValueError(f"Unknown workspace category: {category}")
    path = os.path.join(WORKSPACE_ROOT, category)
    os.makedirs(path, exist_ok=True)
    return path


def ensure_workspace() -> None:
    """Creates the full folder structure up front. Safe to call repeatedly."""
    for cat in CATEGORIES:
        _category_dir(cat)


def get_category_dir(category: str) -> str:
    return _category_dir(category)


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


# ──────────────────────────────────────────────────────────────────────────
# IMPORT — the ONE place a person still needs an OS file picker: bringing a
# brand new file into the app for the first time.
# ──────────────────────────────────────────────────────────────────────────

def import_file(src_path: str, category: str = "originals") -> Result:
    """Copies an external file into the workspace. Returns the new in-app path."""
    try:
        if not os.path.isfile(src_path):
            return False, f"File not found: {src_path}"
        dest_dir = _category_dir(category)
        dest_path = _unique_path(os.path.join(dest_dir, os.path.basename(src_path)))
        shutil.copy2(src_path, dest_path)
        return True, {"path": dest_path, "name": os.path.basename(dest_path)}
    except Exception as e:
        return False, f"Import failed: {e}"


def import_folder(src_path: str, category: str = "originals") -> Result:
    """Copies an external folder (and everything in it) into the workspace."""
    try:
        src_path = src_path.rstrip("/\\")
        if not os.path.isdir(src_path):
            return False, f"Folder not found: {src_path}"
        dest_dir = _category_dir(category)
        dest_path = _unique_path(os.path.join(dest_dir, os.path.basename(src_path)))
        shutil.copytree(src_path, dest_path)
        return True, {"path": dest_path, "name": os.path.basename(dest_path)}
    except Exception as e:
        return False, f"Folder import failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# LISTING — what the UI renders instead of an OS file dialog
# ──────────────────────────────────────────────────────────────────────────

def list_files(category: str) -> Result:
    try:
        dest_dir = _category_dir(category)
        entries = []
        for name in sorted(os.listdir(dest_dir)):
            full_path = os.path.join(dest_dir, name)
            is_dir = os.path.isdir(full_path)
            try:
                size = _dir_size(full_path) if is_dir else os.path.getsize(full_path)
                mtime = os.path.getmtime(full_path)
            except OSError:
                continue
            entries.append({
                "name": name,
                "path": full_path,
                "is_dir": is_dir,
                "size": size,
                "modified": datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat(),
            })
        entries.sort(key=lambda e: e["modified"], reverse=True)
        return True, entries
    except Exception as e:
        return False, f"Failed to list workspace files: {e}"


def _dir_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def output_path(category: str, filename: str) -> str:
    """Returns a free (non-colliding) path inside `category` for a new output file."""
    return _unique_path(os.path.join(_category_dir(category), filename))


# ──────────────────────────────────────────────────────────────────────────
# REMOVE / RENAME — managing files without leaving the app
# ──────────────────────────────────────────────────────────────────────────

def delete_file(path: str) -> Result:
    try:
        if not os.path.exists(path):
            return False, f"Not found: {path}"
        if not path.startswith(WORKSPACE_ROOT):
            return False, "Refusing to delete a path outside the workspace."
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
        return True, {"path": path}
    except Exception as e:
        return False, f"Delete failed: {e}"


def rename_file(path: str, new_name: str) -> Result:
    try:
        if not os.path.exists(path):
            return False, f"Not found: {path}"
        if not path.startswith(WORKSPACE_ROOT):
            return False, "Refusing to rename a path outside the workspace."
        new_path = os.path.join(os.path.dirname(path), new_name)
        new_path = _unique_path(new_path)
        os.rename(path, new_path)
        return True, {"path": new_path}
    except Exception as e:
        return False, f"Rename failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# OPTIONAL ESCAPE HATCH — reveal a workspace file in the OS file manager,
# for the cases where the person genuinely needs to use the result outside
# the app (e.g. opening a decrypted video, or sharing a stego image).
# ──────────────────────────────────────────────────────────────────────────

def reveal_in_os_file_manager(path: str) -> Result:
    try:
        if not os.path.exists(path):
            return False, f"Not found: {path}"
        if sys.platform.startswith("win"):
            subprocess.run(["explorer", "/select,", os.path.normpath(path)])
        elif sys.platform == "darwin":
            subprocess.run(["open", "-R", path])
        else:
            subprocess.run(["xdg-open", os.path.dirname(path)])
        return True, {"path": path}
    except Exception as e:
        return False, f"Failed to open file manager: {e}"


def export_file(src_path: str, dest_path: str) -> Result:
    """Copies a workspace file OUT to an arbitrary external location the user picks."""
    try:
        if not os.path.exists(src_path):
            return False, f"Not found: {src_path}"
        if os.path.isdir(src_path):
            shutil.copytree(src_path, dest_path)
        else:
            shutil.copy2(src_path, dest_path)
        return True, {"path": dest_path}
    except Exception as e:
        return False, f"Export failed: {e}"
