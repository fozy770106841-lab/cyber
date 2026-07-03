"""
core/integrity.py
==================
File Integrity Checker — computes SHA-256 checksums of files/folders and
stores them in a local SQLite DB. Later you can verify any file against its
stored hash to detect tampering, corruption, or accidental modification.
NO UI IMPORTS.
"""
from __future__ import annotations

import hashlib
import os
import sqlite3
from datetime import datetime, timezone
from typing import Tuple, Union

Result = Tuple[bool, Union[str, dict, list]]
DEFAULT_DB = os.path.join(os.path.expanduser("~"), ".ciphermaster_pro", "integrity.db")
CHUNK = 64 * 1024


def _now() -> str: return datetime.now(timezone.utc).isoformat()


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


class IntegrityChecker:
    def __init__(self, db_path: str = DEFAULT_DB):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        with self._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS hashes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                size INTEGER NOT NULL,
                recorded_at TEXT NOT NULL,
                label TEXT)""")
            c.commit()

    def _connect(self): return sqlite3.connect(self.db_path, timeout=5)

    def record(self, path: str, label: str = "") -> Result:
        try:
            if not os.path.isfile(path):
                return False, f"File not found: {path}"
            sha = _sha256_file(path)
            size = os.path.getsize(path)
            with self._connect() as c:
                c.execute("DELETE FROM hashes WHERE path=?", (path,))
                cur = c.execute(
                    "INSERT INTO hashes (path,sha256,size,recorded_at,label) VALUES (?,?,?,?,?)",
                    (path, sha, size, _now(), label))
                c.commit()
            return True, {"id": cur.lastrowid, "path": path, "sha256": sha, "size": size}
        except Exception as e:
            return False, f"Record failed: {e}"

    def verify(self, path: str) -> Result:
        try:
            with self._connect() as c:
                row = c.execute(
                    "SELECT sha256,size,recorded_at,label FROM hashes WHERE path=?", (path,)).fetchone()
            if not row:
                return False, f"No recorded hash for: {path}\nRun 'Record' first."
            stored_sha, stored_size, recorded_at, label = row
            if not os.path.isfile(path):
                return False, f"File missing (was it deleted/moved?): {path}"
            current_sha = _sha256_file(path)
            current_size = os.path.getsize(path)
            ok = current_sha == stored_sha
            return True, {
                "path": path, "ok": ok,
                "stored_sha256": stored_sha, "current_sha256": current_sha,
                "stored_size": stored_size, "current_size": current_size,
                "recorded_at": recorded_at, "label": label,
            }
        except Exception as e:
            return False, f"Verify failed: {e}"

    def record_folder(self, folder_path: str, label: str = "") -> Result:
        try:
            if not os.path.isdir(folder_path):
                return False, f"Folder not found: {folder_path}"
            results = []
            for root, _, files in os.walk(folder_path):
                for fname in files:
                    fp = os.path.join(root, fname)
                    ok, res = self.record(fp, label)
                    results.append({"path": fp, "ok": ok, "result": res})
            ok_count = sum(1 for r in results if r["ok"])
            return True, {"total": len(results), "recorded": ok_count, "files": results}
        except Exception as e:
            return False, f"Folder record failed: {e}"

    def verify_folder(self, folder_path: str) -> Result:
        try:
            with self._connect() as c:
                rows = c.execute(
                    "SELECT path FROM hashes WHERE path LIKE ?", (folder_path.rstrip("/\\") + "%",)).fetchall()
            if not rows:
                return False, f"No recorded hashes under: {folder_path}"
            results = []
            for (path,) in rows:
                ok, res = self.verify(path)
                results.append({"path": path, "ok": ok and res.get("ok", False) if ok else False, "detail": res})
            passed = sum(1 for r in results if r["ok"])
            return True, {"total": len(results), "passed": passed, "failed": len(results) - passed, "files": results}
        except Exception as e:
            return False, f"Folder verify failed: {e}"

    def list_records(self) -> Result:
        try:
            with self._connect() as c:
                rows = c.execute(
                    "SELECT id,path,sha256,size,recorded_at,label FROM hashes ORDER BY recorded_at DESC").fetchall()
            return True, [{"id": r[0], "path": r[1], "sha256": r[2],
                           "size": r[3], "recorded_at": r[4], "label": r[5]} for r in rows]
        except Exception as e:
            return False, f"List failed: {e}"

    def delete_record(self, path: str) -> Result:
        try:
            with self._connect() as c:
                cur = c.execute("DELETE FROM hashes WHERE path=?", (path,))
                c.commit()
            if cur.rowcount == 0:
                return False, f"No record found for: {path}"
            return True, {"path": path}
        except Exception as e:
            return False, f"Delete failed: {e}"

    def compute_only(self, path: str) -> Result:
        """Compute SHA-256 without storing — just for display/copy."""
        try:
            if not os.path.isfile(path):
                return False, f"File not found: {path}"
            sha = _sha256_file(path)
            return True, {"path": path, "sha256": sha, "size": os.path.getsize(path)}
        except Exception as e:
            return False, f"Hash computation failed: {e}"
