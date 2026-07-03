"""
core/notes.py
==============
Encrypted Notes — stores titled, timestamped notes encrypted with
AES-256-GCM. Uses the same PBKDF2 key-derivation as the rest of the suite
but keeps its own dedicated SQLite file so notes are independent of the
Vault (different master password is fine).

Every note row: id, title (plaintext, so search works), encrypted_body,
nonce, tag, created_at, updated_at.
"""
from __future__ import annotations

import os
import sqlite3
import struct
from datetime import datetime, timezone
from typing import List, Optional, Tuple, Union
import base64

from core.ciphers import aes_gcm_decrypt_bytes, aes_gcm_encrypt_bytes, derive_key_pbkdf2

Result = Tuple[bool, Union[str, dict, list]]
DEFAULT_DB = os.path.join(os.path.expanduser("~"), ".ciphermaster_pro", "notes.db")
VERIFIER = b"CMP_NOTES_V1"


def _b64(b: bytes) -> str: return base64.b64encode(b).decode()
def _unb64(s: str) -> bytes: return base64.b64decode(s)
def _now() -> str: return datetime.now(timezone.utc).isoformat()


class NotesManager:
    def __init__(self, db_path: str = DEFAULT_DB):
        self.db_path = db_path
        self._key: Optional[bytes] = None
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self._ensure_schema()

    def _connect(self): return sqlite3.connect(self.db_path, timeout=5)

    def _ensure_schema(self):
        with self._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                encrypted_body TEXT NOT NULL,
                nonce TEXT NOT NULL,
                tag TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY, salt TEXT, iterations INTEGER,
                nonce TEXT, verifier TEXT)""")
            c.commit()

    def is_initialized(self) -> bool:
        with self._connect() as c:
            return c.execute("SELECT 1 FROM meta WHERE key='master'").fetchone() is not None

    def setup(self, password: str) -> Result:
        if self.is_initialized():
            return False, "Notes already initialized."
        ok, d = derive_key_pbkdf2(password)
        if not ok: return False, d
        ok2, enc = aes_gcm_encrypt_bytes(VERIFIER, d["key"])
        if not ok2: return False, enc
        ct, tag = enc["ciphertext"][:-16], enc["ciphertext"][-16:]
        with self._connect() as c:
            c.execute("INSERT INTO meta VALUES (?,?,?,?,?)",
                      ("master", _b64(d["salt"]), d["iterations"],
                       _b64(enc["nonce"]), _b64(enc["ciphertext"])))
            c.commit()
        self._key = d["key"]
        return True, "Notes initialized."

    # Alias so NotesManager satisfies the same "lockable manager" contract
    # as VaultManager (required by desktop_ui's shared LockedScreenBase).
    setup_master_password = setup

    def unlock(self, password: str) -> Result:
        with self._connect() as c:
            row = c.execute("SELECT salt,iterations,nonce,verifier FROM meta WHERE key='master'").fetchone()
        if not row: return False, "Not initialized."
        salt, iters, nonce, verifier = row
        ok, d = derive_key_pbkdf2(password, salt=_unb64(salt), iterations=iters)
        if not ok: return False, d
        ok2, plain = aes_gcm_decrypt_bytes(_unb64(verifier), d["key"], _unb64(nonce))
        if not ok2 or plain != VERIFIER: return False, "Wrong password."
        self._key = d["key"]
        return True, "Notes unlocked."

    def lock(self): self._key = None

    def is_unlocked(self) -> bool: return self._key is not None

    def _enc(self, text: str):
        ok, enc = aes_gcm_encrypt_bytes(text.encode(), self._key)
        if not ok: raise RuntimeError(enc)
        ct, tag = enc["ciphertext"][:-16], enc["ciphertext"][-16:]
        return _b64(ct), _b64(enc["nonce"]), _b64(tag)

    def _dec(self, ct_b64, nonce_b64, tag_b64) -> str:
        ct = _unb64(ct_b64) + _unb64(tag_b64)
        ok, plain = aes_gcm_decrypt_bytes(ct, self._key, _unb64(nonce_b64))
        if not ok: raise RuntimeError("decryption failed")
        return plain.decode()

    def add_note(self, title: str, body: str) -> Result:
        if not self._key: return False, "Notes locked."
        try:
            enc_body, nonce, tag = self._enc(body)
            now = _now()
            with self._connect() as c:
                cur = c.execute(
                    "INSERT INTO notes (title,encrypted_body,nonce,tag,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                    (title, enc_body, nonce, tag, now, now))
                c.commit()
            return True, {"id": cur.lastrowid, "title": title}
        except Exception as e:
            return False, f"Add note failed: {e}"

    def list_notes(self) -> Result:
        if not self._key: return False, "Notes locked."
        try:
            with self._connect() as c:
                rows = c.execute("SELECT id,title,created_at,updated_at FROM notes ORDER BY updated_at DESC").fetchall()
            return True, [{"id": r[0], "title": r[1], "created_at": r[2], "updated_at": r[3]} for r in rows]
        except Exception as e:
            return False, f"List notes failed: {e}"

    def get_note(self, note_id: int) -> Result:
        if not self._key: return False, "Notes locked."
        try:
            with self._connect() as c:
                row = c.execute("SELECT id,title,encrypted_body,nonce,tag,created_at,updated_at FROM notes WHERE id=?", (note_id,)).fetchone()
            if not row: return False, f"Note {note_id} not found."
            body = self._dec(row[2], row[3], row[4])
            return True, {"id": row[0], "title": row[1], "body": body, "created_at": row[5], "updated_at": row[6]}
        except Exception as e:
            return False, f"Get note failed: {e}"

    def update_note(self, note_id: int, title: str, body: str) -> Result:
        if not self._key: return False, "Notes locked."
        try:
            enc_body, nonce, tag = self._enc(body)
            with self._connect() as c:
                cur = c.execute("UPDATE notes SET title=?,encrypted_body=?,nonce=?,tag=?,updated_at=? WHERE id=?",
                                (title, enc_body, nonce, tag, _now(), note_id))
                c.commit()
            if cur.rowcount == 0: return False, f"Note {note_id} not found."
            return True, {"id": note_id, "title": title}
        except Exception as e:
            return False, f"Update note failed: {e}"

    def delete_note(self, note_id: int) -> Result:
        if not self._key: return False, "Notes locked."
        try:
            with self._connect() as c:
                cur = c.execute("DELETE FROM notes WHERE id=?", (note_id,))
                c.commit()
            if cur.rowcount == 0: return False, f"Note {note_id} not found."
            return True, {"id": note_id}
        except Exception as e:
            return False, f"Delete note failed: {e}"

    def search_notes(self, query: str) -> Result:
        if not self._key: return False, "Notes locked."
        try:
            with self._connect() as c:
                rows = c.execute(
                    "SELECT id,title,created_at,updated_at FROM notes WHERE title LIKE ? ORDER BY updated_at DESC",
                    (f"%{query}%",)).fetchall()
            return True, [{"id": r[0], "title": r[1], "created_at": r[2], "updated_at": r[3]} for r in rows]
        except Exception as e:
            return False, f"Search failed: {e}"
