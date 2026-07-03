"""
core/database.py
=================
Zero-Knowledge Vault. NO UI IMPORTS ALLOWED IN THIS FILE — pure logic,
shared by desktop_ui, mobile_ui, and the CLI.

ZERO-KNOWLEDGE PRINCIPLE:
    Nothing sensitive ever touches disk in plaintext. The master password
    itself is NEVER stored — only a salt and an encrypted "verifier" token
    are kept, so we can check a candidate password by trying to decrypt the
    verifier with it (AES-GCM's auth tag will reject any wrong key).
    All vault data is encrypted client-side (here, in this module) BEFORE
    SQLite ever sees it.

SCHEMA (matches the spec's three tables):
    vault    (id, service, encrypted_user, encrypted_pass, nonce, tag, created_at)
    logs     (id, timestamp, action, encrypted_detail, nonce, tag)
    settings (key, salt, iterations, nonce, verifier)   -- key = 'master' or 'panic'

CRYPTO NOTE ON nonce/tag COLUMNS:
    Each vault row encrypts TWO independent values (username, password) —
    AES-GCM requires a UNIQUE nonce per encryption, so reusing one nonce for
    both would be a real vulnerability. To honor the spec's single
    `nonce`/`tag` columns while staying cryptographically correct, this
    module packs both fields' nonces into one `nonce` column (24 bytes:
    12+12) and both tags into one `tag` column (32 bytes: 16+16), base64
    encoded. They're unpacked again on read. See _pack_pair / _unpack_pair.

PANIC MODE (per spec):
    panic_wipe() does exactly the required sequence: overwrite the database
    file(s) with random bytes -> delete them -> clear in-memory key/state.
    It deliberately does NOT call sys.exit() itself (that would make this
    module untestable and kill whatever process imports it). The caller
    (main.py / desktop_ui / mobile_ui) must call sys.exit() immediately
    after panic_wipe() succeeds — see panic_wipe_and_exit() below for a
    convenience wrapper that does both, for direct use by a real app.
"""

from __future__ import annotations

import base64
import os
import sqlite3
import sys
from datetime import datetime, timezone
from typing import List, Optional, Tuple, Union

from core.ciphers import aes_gcm_decrypt_bytes, aes_gcm_encrypt_bytes, derive_key_pbkdf2

Result = Tuple[bool, Union[str, dict, list]]

VERIFIER_PLAINTEXT = b"CIPHERMASTER_PRO_VAULT_OK_V1"
DEFAULT_DB_PATH = os.path.join(os.path.expanduser("~"), ".ciphermaster_pro", "vault.db")


# ──────────────────────────────────────────────────────────────────────────
# INTERNAL HELPERS
# ──────────────────────────────────────────────────────────────────────────

def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text)


def _split_ct_tag(ciphertext_with_tag: bytes) -> Tuple[bytes, bytes]:
    """cryptography's AESGCM.encrypt() appends a 16-byte tag — split it back off."""
    return ciphertext_with_tag[:-16], ciphertext_with_tag[-16:]


def _join_ct_tag(ciphertext: bytes, tag: bytes) -> bytes:
    return ciphertext + tag


def _pack_pair(a: bytes, b: bytes) -> str:
    return _b64(a + b)


def _unpack_pair(packed: str, split_at: int) -> Tuple[bytes, bytes]:
    raw = _unb64(packed)
    return raw[:split_at], raw[split_at:]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class VaultManager:
    """One instance per open vault database. Holds the derived AES key
    ONLY in memory (self._key) while unlocked — never persisted, never logged."""

    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        self._key: Optional[bytes] = None
        self._unlocked: bool = False
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self._ensure_schema()

    # ------------------------------------------------------------------
    # SCHEMA
    # ------------------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=5)

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS vault (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    service TEXT NOT NULL,
                    encrypted_user TEXT NOT NULL,
                    encrypted_pass TEXT NOT NULL,
                    nonce TEXT NOT NULL,
                    tag TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    action TEXT NOT NULL,
                    encrypted_detail TEXT,
                    nonce TEXT,
                    tag TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    salt TEXT NOT NULL,
                    iterations INTEGER NOT NULL,
                    nonce TEXT NOT NULL,
                    verifier TEXT NOT NULL
                )
            """)
            conn.commit()
            self._migrate_columns(conn)

    def _migrate_columns(self, conn: sqlite3.Connection) -> None:
        """
        Adds columns introduced after the original schema (category, favorite,
        TOTP secret fields) to vault databases created by earlier versions of
        this app. ALTER TABLE ADD COLUMN is safe to retry — SQLite raises
        'duplicate column name' if it already exists, which we just ignore.
        """
        migrations = [
            "ALTER TABLE vault ADD COLUMN category TEXT DEFAULT ''",
            "ALTER TABLE vault ADD COLUMN favorite INTEGER DEFAULT 0",
            "ALTER TABLE vault ADD COLUMN deleted_at TEXT",
        ]
        for sql in migrations:
            try:
                conn.execute(sql)
                conn.commit()
            except sqlite3.OperationalError:
                pass  # column already exists from a previous run — fine

    # ------------------------------------------------------------------
    # MASTER PASSWORD LIFECYCLE
    # ------------------------------------------------------------------
    def is_initialized(self) -> bool:
        try:
            with self._connect() as conn:
                row = conn.execute("SELECT 1 FROM settings WHERE key = 'master'").fetchone()
            return row is not None
        except Exception:
            return False

    def setup_master_password(self, password: str) -> Result:
        try:
            if self.is_initialized():
                return False, "Vault already initialized. Use unlock() instead, or reset the vault first."
            if not password or len(password) < 4:
                return False, "Master password must be at least 4 characters."

            ok, derived = derive_key_pbkdf2(password)
            if not ok:
                return False, derived
            key, salt, iterations = derived["key"], derived["salt"], derived["iterations"]

            ok2, enc = aes_gcm_encrypt_bytes(VERIFIER_PLAINTEXT, key)
            if not ok2:
                return False, enc

            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO settings (key, salt, iterations, nonce, verifier) VALUES (?,?,?,?,?)",
                    ("master", _b64(salt), iterations, _b64(enc["nonce"]), _b64(enc["ciphertext"])),
                )
                conn.commit()

            self._key, self._unlocked = key, True
            self._log("vault_initialized")
            return True, "Vault created and unlocked."
        except Exception as e:
            return False, f"Failed to initialize vault: {e}"

    def unlock(self, password: str) -> Result:
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT salt, iterations, nonce, verifier FROM settings WHERE key = 'master'"
                ).fetchone()
            if row is None:
                return False, "Vault has not been initialized yet. Call setup_master_password() first."

            salt, iterations, nonce, verifier = row
            ok, derived = derive_key_pbkdf2(password, salt=_unb64(salt), iterations=iterations)
            if not ok:
                return False, derived

            ok2, plaintext = aes_gcm_decrypt_bytes(_unb64(verifier), derived["key"], _unb64(nonce))
            if not ok2 or plaintext != VERIFIER_PLAINTEXT:
                self._log("unlock_failed")
                return False, "Incorrect master password."

            self._key, self._unlocked = derived["key"], True
            self._log("vault_unlocked")
            return True, "Vault unlocked."
        except Exception as e:
            return False, f"Unlock failed: {e}"

    def lock(self) -> None:
        """Clears the in-memory key. The vault file itself is untouched."""
        if self._unlocked:
            self._log("vault_locked")
        self._key = None
        self._unlocked = False

    def is_unlocked(self) -> bool:
        return self._unlocked

    def touch_activity(self) -> None:
        """Call this on any user interaction. Used by the UI's auto-lock timer
        to know how long the vault has sat idle. No-op if locked."""
        import time
        self._last_activity = time.monotonic()

    def seconds_since_activity(self) -> float:
        import time
        last = getattr(self, "_last_activity", None)
        if last is None:
            self.touch_activity()
            return 0.0
        return time.monotonic() - last

    # ------------------------------------------------------------------
    # PANIC PASSWORD
    # ------------------------------------------------------------------
    def set_panic_password(self, panic_password: str) -> Result:
        try:
            if not self._unlocked:
                return False, "Unlock the vault first to configure a panic password."
            if not panic_password or len(panic_password) < 4:
                return False, "Panic password must be at least 4 characters."

            # Refuse if it's identical to the master password (defeats the purpose).
            is_same, _ = self._try_password_against("master", panic_password)
            if is_same:
                return False, "Panic password must be different from the master password."

            ok, derived = derive_key_pbkdf2(panic_password)
            if not ok:
                return False, derived
            key, salt, iterations = derived["key"], derived["salt"], derived["iterations"]

            ok2, enc = aes_gcm_encrypt_bytes(VERIFIER_PLAINTEXT, key)
            if not ok2:
                return False, enc

            with self._connect() as conn:
                conn.execute("DELETE FROM settings WHERE key = 'panic'")
                conn.execute(
                    "INSERT INTO settings (key, salt, iterations, nonce, verifier) VALUES (?,?,?,?,?)",
                    ("panic", _b64(salt), iterations, _b64(enc["nonce"]), _b64(enc["ciphertext"])),
                )
                conn.commit()

            self._log("panic_password_set")
            return True, "Panic password configured."
        except Exception as e:
            return False, f"Failed to set panic password: {e}"

    def _try_password_against(self, settings_key: str, candidate: str) -> Tuple[bool, Optional[bytes]]:
        """Internal: tests `candidate` against a stored verifier WITHOUT requiring the vault to be unlocked."""
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT salt, iterations, nonce, verifier FROM settings WHERE key = ?", (settings_key,)
                ).fetchone()
            if row is None:
                return False, None
            salt, iterations, nonce, verifier = row
            ok, derived = derive_key_pbkdf2(candidate, salt=_unb64(salt), iterations=iterations)
            if not ok:
                return False, None
            ok2, plaintext = aes_gcm_decrypt_bytes(_unb64(verifier), derived["key"], _unb64(nonce))
            if ok2 and plaintext == VERIFIER_PLAINTEXT:
                return True, derived["key"]
            return False, None
        except Exception:
            return False, None

    def check_panic_password(self, candidate: str) -> bool:
        """
        Call this BEFORE unlock() at your lock screen: if it returns True,
        trigger panic_wipe() immediately instead of attempting a normal unlock.
        Works even while the vault is locked — that's the whole point.
        """
        matched, _ = self._try_password_against("panic", candidate)
        return matched

    # ------------------------------------------------------------------
    # VAULT ENTRIES (CRUD) — all require an unlocked vault
    # ------------------------------------------------------------------
    def _require_unlocked(self) -> Optional[str]:
        if not self._unlocked or self._key is None:
            return "Vault is locked. Unlock it first."
        return None

    def add_entry(self, service: str, username: str, password: str, notes: str = "",
                  category: str = "", favorite: bool = False, totp_secret: str = "") -> Result:
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            import json
            ok_u, enc_u = aes_gcm_encrypt_bytes(username.encode("utf-8"), self._key)
            if not ok_u:
                return False, enc_u
            pass_payload = json.dumps({
                "password": password, "notes": notes, "totp_secret": totp_secret,
            }).encode("utf-8")
            ok_p, enc_p = aes_gcm_encrypt_bytes(pass_payload, self._key)
            if not ok_p:
                return False, enc_p

            ct_u, tag_u = _split_ct_tag(enc_u["ciphertext"])
            ct_p, tag_p = _split_ct_tag(enc_p["ciphertext"])

            with self._connect() as conn:
                cur = conn.execute(
                    "INSERT INTO vault (service, encrypted_user, encrypted_pass, nonce, tag, "
                    "created_at, category, favorite) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        service,
                        _b64(ct_u),
                        _b64(ct_p),
                        _pack_pair(enc_u["nonce"], enc_p["nonce"]),
                        _pack_pair(tag_u, tag_p),
                        _now_iso(),
                        category,
                        1 if favorite else 0,
                    ),
                )
                conn.commit()
                new_id = cur.lastrowid

            self._log("entry_added", service)
            return True, {"id": new_id, "service": service}
        except Exception as e:
            return False, f"Failed to add entry: {e}"

    def get_entries(self, category: Optional[str] = None) -> Result:
        """Lists entries WITHOUT decrypting credentials — id/service/created_at/category/favorite only."""
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            with self._connect() as conn:
                if category:
                    rows = conn.execute(
                        "SELECT id, service, created_at, category, favorite FROM vault "
                        "WHERE category = ? AND deleted_at IS NULL ORDER BY favorite DESC, service COLLATE NOCASE",
                        (category,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT id, service, created_at, category, favorite FROM vault "
                        "WHERE deleted_at IS NULL ORDER BY favorite DESC, service COLLATE NOCASE"
                    ).fetchall()
            return True, [
                {"id": r[0], "service": r[1], "created_at": r[2],
                 "category": r[3] or "", "favorite": bool(r[4])} for r in rows
            ]
        except Exception as e:
            return False, f"Failed to list entries: {e}"

    def list_categories(self) -> Result:
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT DISTINCT category FROM vault WHERE category != '' AND deleted_at IS NULL "
                    "ORDER BY category COLLATE NOCASE"
                ).fetchall()
            return True, [r[0] for r in rows]
        except Exception as e:
            return False, f"Failed to list categories: {e}"

    def set_favorite(self, entry_id: int, favorite: bool) -> Result:
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            with self._connect() as conn:
                cur = conn.execute("UPDATE vault SET favorite=? WHERE id=?", (1 if favorite else 0, entry_id))
                conn.commit()
            if cur.rowcount == 0:
                return False, f"No vault entry with id {entry_id}."
            return True, {"id": entry_id, "favorite": favorite}
        except Exception as e:
            return False, f"Failed to update favorite: {e}"

    def search_entries(self, query: str) -> Result:
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT id, service, created_at, category, favorite FROM vault "
                    "WHERE service LIKE ? AND deleted_at IS NULL ORDER BY favorite DESC, service COLLATE NOCASE",
                    (f"%{query}%",),
                ).fetchall()
            return True, [
                {"id": r[0], "service": r[1], "created_at": r[2],
                 "category": r[3] or "", "favorite": bool(r[4])} for r in rows
            ]
        except Exception as e:
            return False, f"Search failed: {e}"

    def get_entry(self, entry_id: int) -> Result:
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            import json
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT service, encrypted_user, encrypted_pass, nonce, tag, created_at, category, favorite "
                    "FROM vault WHERE id = ?", (entry_id,)
                ).fetchone()
            if row is None:
                return False, f"No vault entry with id {entry_id}."

            service, enc_user_b64, enc_pass_b64, nonce_b64, tag_b64, created_at, category, favorite = row
            nonce_u, nonce_p = _unpack_pair(nonce_b64, 12)
            tag_u, tag_p = _unpack_pair(tag_b64, 16)

            ok_u, username_bytes = aes_gcm_decrypt_bytes(
                _join_ct_tag(_unb64(enc_user_b64), tag_u), self._key, nonce_u
            )
            if not ok_u:
                return False, "Failed to decrypt username (vault may be corrupted)."

            ok_p, pass_payload_bytes = aes_gcm_decrypt_bytes(
                _join_ct_tag(_unb64(enc_pass_b64), tag_p), self._key, nonce_p
            )
            if not ok_p:
                return False, "Failed to decrypt password (vault may be corrupted)."

            pass_payload = json.loads(pass_payload_bytes.decode("utf-8"))
            return True, {
                "id": entry_id,
                "service": service,
                "username": username_bytes.decode("utf-8"),
                "password": pass_payload.get("password", ""),
                "notes": pass_payload.get("notes", ""),
                "totp_secret": pass_payload.get("totp_secret", ""),
                "category": category or "",
                "favorite": bool(favorite),
                "created_at": created_at,
            }
        except Exception as e:
            return False, f"Failed to read entry: {e}"

    def update_entry(self, entry_id: int, service: str, username: str, password: str, notes: str = "",
                      category: str = "", favorite: bool = False, totp_secret: str = "") -> Result:
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            import json
            ok_u, enc_u = aes_gcm_encrypt_bytes(username.encode("utf-8"), self._key)
            if not ok_u:
                return False, enc_u
            pass_payload = json.dumps({
                "password": password, "notes": notes, "totp_secret": totp_secret,
            }).encode("utf-8")
            ok_p, enc_p = aes_gcm_encrypt_bytes(pass_payload, self._key)
            if not ok_p:
                return False, enc_p

            ct_u, tag_u = _split_ct_tag(enc_u["ciphertext"])
            ct_p, tag_p = _split_ct_tag(enc_p["ciphertext"])

            with self._connect() as conn:
                cur = conn.execute(
                    "UPDATE vault SET service=?, encrypted_user=?, encrypted_pass=?, nonce=?, tag=?, "
                    "category=?, favorite=? WHERE id=?",
                    (
                        service, _b64(ct_u), _b64(ct_p),
                        _pack_pair(enc_u["nonce"], enc_p["nonce"]),
                        _pack_pair(tag_u, tag_p),
                        category, 1 if favorite else 0,
                        entry_id,
                    ),
                )
                conn.commit()
                if cur.rowcount == 0:
                    return False, f"No vault entry with id {entry_id}."

            self._log("entry_updated", service)
            return True, {"id": entry_id, "service": service}
        except Exception as e:
            return False, f"Failed to update entry: {e}"

    def delete_entry(self, entry_id: int) -> Result:
        """
        Soft-delete: moves the entry to Trash (sets deleted_at) instead of
        removing it immediately. It stops appearing in get_entries()/
        search_entries() right away, but can be restored from list_trash()
        for TRASH_RETENTION_DAYS before being purged for good. Use
        purge_entry() to skip the trash and delete permanently right away.
        """
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT service FROM vault WHERE id = ? AND deleted_at IS NULL", (entry_id,)
                ).fetchone()
                cur = conn.execute(
                    "UPDATE vault SET deleted_at=? WHERE id=? AND deleted_at IS NULL",
                    (_now_iso(), entry_id),
                )
                conn.commit()
            if cur.rowcount == 0:
                return False, f"No vault entry with id {entry_id}."
            self._log("entry_trashed", row[0] if row else "")
            return True, {"id": entry_id}
        except Exception as e:
            return False, f"Failed to delete entry: {e}"

    def list_trash(self) -> Result:
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT id, service, deleted_at FROM vault WHERE deleted_at IS NOT NULL "
                    "ORDER BY deleted_at DESC"
                ).fetchall()
            return True, [{"id": r[0], "service": r[1], "deleted_at": r[2]} for r in rows]
        except Exception as e:
            return False, f"Failed to list trash: {e}"

    def restore_entry(self, entry_id: int) -> Result:
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT service FROM vault WHERE id = ? AND deleted_at IS NOT NULL", (entry_id,)
                ).fetchone()
                cur = conn.execute(
                    "UPDATE vault SET deleted_at=NULL WHERE id=? AND deleted_at IS NOT NULL", (entry_id,)
                )
                conn.commit()
            if cur.rowcount == 0:
                return False, f"No trashed entry with id {entry_id}."
            self._log("entry_restored", row[0] if row else "")
            return True, {"id": entry_id}
        except Exception as e:
            return False, f"Failed to restore entry: {e}"

    def purge_entry(self, entry_id: int) -> Result:
        """Permanently deletes a single entry (from Trash, or directly — works either way)."""
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            with self._connect() as conn:
                row = conn.execute("SELECT service FROM vault WHERE id = ?", (entry_id,)).fetchone()
                cur = conn.execute("DELETE FROM vault WHERE id = ?", (entry_id,))
                conn.commit()
            if cur.rowcount == 0:
                return False, f"No vault entry with id {entry_id}."
            self._log("entry_purged", row[0] if row else "")
            return True, {"id": entry_id}
        except Exception as e:
            return False, f"Failed to purge entry: {e}"

    def empty_trash(self) -> Result:
        """Permanently deletes EVERY trashed entry at once."""
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            with self._connect() as conn:
                cur = conn.execute("DELETE FROM vault WHERE deleted_at IS NOT NULL")
                conn.commit()
            self._log("trash_emptied", f"{cur.rowcount} entries")
            return True, {"purged_count": cur.rowcount}
        except Exception as e:
            return False, f"Failed to empty trash: {e}"

    def auto_purge_old_trash(self, retention_days: int = 30) -> Result:
        """
        Permanently removes trashed entries older than `retention_days`.
        Safe to call on every unlock — does nothing if there's nothing to purge.
        """
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            from datetime import timedelta
            cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
            with self._connect() as conn:
                cur = conn.execute(
                    "DELETE FROM vault WHERE deleted_at IS NOT NULL AND deleted_at < ?", (cutoff,)
                )
                conn.commit()
            if cur.rowcount:
                self._log("trash_auto_purged", f"{cur.rowcount} entries")
            return True, {"purged_count": cur.rowcount}
        except Exception as e:
            return False, f"Auto-purge failed: {e}"

    def find_duplicate_passwords(self) -> Result:
        """
        Decrypts every entry's password just long enough to group identical
        ones, then discards the plaintext. Returns groups of 2+ entries that
        share the same password — a classic password-hygiene red flag.
        Does NOT log or persist any plaintext password anywhere.
        """
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            ok, entries = self.get_entries()
            if not ok:
                return False, entries

            by_password: dict = {}
            for summary in entries:
                ok2, full = self.get_entry(summary["id"])
                if not ok2:
                    continue  # skip unreadable/corrupted rows rather than failing the whole scan
                pw = full.get("password", "")
                if not pw:
                    continue
                by_password.setdefault(pw, []).append({"id": full["id"], "service": full["service"]})

            groups = [members for members in by_password.values() if len(members) > 1]
            groups.sort(key=lambda g: -len(g))
            return True, {"duplicate_groups": groups, "total_duplicate_entries": sum(len(g) for g in groups)}
        except Exception as e:
            return False, f"Duplicate scan failed: {e}"

    def find_weak_passwords(self, min_bits: float = 60.0) -> Result:
        """
        Decrypts every entry's password just long enough to score its
        entropy via core.password_gen.calculate_entropy(), then discards
        the plaintext. Returns every entry scoring below `min_bits` of
        entropy (default 60 bits = the "Strong" threshold), weakest first.
        Does NOT log or persist any plaintext password anywhere.
        """
        err = self._require_unlocked()
        if err:
            return False, err
        try:
            from core.password_gen import calculate_entropy

            ok, entries = self.get_entries()
            if not ok:
                return False, entries

            weak = []
            for summary in entries:
                ok2, full = self.get_entry(summary["id"])
                if not ok2:
                    continue
                pw = full.get("password", "")
                if not pw:
                    continue
                scored = calculate_entropy(pw)
                if scored["bits"] < min_bits:
                    weak.append({
                        "id": full["id"], "service": full["service"],
                        "bits": scored["bits"], "strength": scored["strength"],
                    })

            weak.sort(key=lambda e: e["bits"])
            return True, {"weak_entries": weak, "total_weak": len(weak)}
        except Exception as e:
            return False, f"Weak password scan failed: {e}"

    # ------------------------------------------------------------------
    # VAULT STATS  (for Dashboard)
    # ------------------------------------------------------------------

    def get_security_score(self) -> dict:
        """
        Calculates a 0-100 security score for the vault.
        Formula:
          • Start at 100
          • -5 per weak password  (max -40)
          • -8 per duplicate group (max -30)
          • +5 bonus if no trash
          • +5 bonus if favorites used (means user is organised)
        Returns: {score, grade, breakdown}
        """
        if not self._unlocked:
            return {"score": 0, "grade": "—", "breakdown": {}}

        stats = self.get_vault_stats()
        total = max(stats.get("total", 0), 1)
        score = 100

        weak_penalty = min(stats.get("weak", 0) * 5, 40)
        dup_penalty  = min(stats.get("duplicates", 0) * 8, 30)
        score -= weak_penalty
        score -= dup_penalty
        if stats.get("trash", 0) == 0:
            score = min(score + 5, 100)
        if stats.get("favorites", 0) > 0:
            score = min(score + 5, 100)
        score = max(0, score)

        if score >= 90:   grade = "Excellent"
        elif score >= 75: grade = "Good"
        elif score >= 55: grade = "Fair"
        elif score >= 35: grade = "Poor"
        else:             grade = "Critical"

        return {
            "score": score,
            "grade": grade,
            "breakdown": {
                "weak_penalty":  weak_penalty,
                "dup_penalty":   dup_penalty,
                "total_entries": total,
            },
        }

    def get_vault_stats(self) -> dict:
        """Returns vault health snapshot — safe to call frequently."""
        empty = {"total":0,"favorites":0,"categories":0,"weak":0,"duplicates":0,"trash":0}
        if not self._unlocked:
            return empty
        try:
            with self._connect() as conn:
                total     = conn.execute("SELECT COUNT(*) FROM vault WHERE deleted_at IS NULL").fetchone()[0]
                favorites = conn.execute("SELECT COUNT(*) FROM vault WHERE deleted_at IS NULL AND favorite=1").fetchone()[0]
                cats      = conn.execute("SELECT COUNT(DISTINCT category) FROM vault WHERE deleted_at IS NULL AND category != ''").fetchone()[0]
                trash     = conn.execute("SELECT COUNT(*) FROM vault WHERE deleted_at IS NOT NULL").fetchone()[0]
            weak = dup = 0
            ok_w, res_w = self.find_weak_passwords()
            if ok_w: weak = res_w.get("total_weak", 0)
            ok_d, res_d = self.find_duplicate_passwords()
            if ok_d: dup = res_d.get("total_duplicate_entries", 0)
            return {"total":total,"favorites":favorites,"categories":cats,"weak":weak,"duplicates":dup,"trash":trash}
        except Exception:
            return empty

    # ------------------------------------------------------------------
    # LOGS
    # ------------------------------------------------------------------
    def _log(self, action: str, detail: str = "") -> None:
        """Best-effort audit log. Never raises — a logging failure must not break a real operation."""
        try:
            enc_detail, nonce, tag = None, None, None
            if detail and self._unlocked and self._key is not None:
                ok, enc = aes_gcm_encrypt_bytes(detail.encode("utf-8"), self._key)
                if ok:
                    ct, t = _split_ct_tag(enc["ciphertext"])
                    enc_detail, nonce, tag = _b64(ct), _b64(enc["nonce"]), _b64(t)
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO logs (timestamp, action, encrypted_detail, nonce, tag) VALUES (?,?,?,?,?)",
                    (_now_iso(), action, enc_detail, nonce, tag),
                )
                conn.commit()
        except Exception:
            pass

    def get_logs(self, limit: int = 100) -> Result:
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT timestamp, action, encrypted_detail, nonce, tag FROM logs "
                    "ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()

            results = []
            for timestamp, action, enc_detail, nonce, tag in rows:
                detail = ""
                if enc_detail and self._unlocked and self._key is not None:
                    try:
                        ok, plain = aes_gcm_decrypt_bytes(
                            _join_ct_tag(_unb64(enc_detail), _unb64(tag)), self._key, _unb64(nonce)
                        )
                        detail = plain.decode("utf-8") if ok else "[decryption failed]"
                    except Exception:
                        detail = "[decryption failed]"
                elif enc_detail:
                    detail = "[locked]"
                results.append({"timestamp": timestamp, "action": action, "detail": detail})
            return True, results
        except Exception as e:
            return False, f"Failed to read logs: {e}"

    # ------------------------------------------------------------------
    # PANIC MODE — secure wipe
    # ------------------------------------------------------------------
    def panic_wipe(self) -> Result:
        """
        Per spec: overwrite the database file(s) with random bytes, delete
        them, then clear the in-memory key. Does NOT terminate the process —
        see panic_wipe_and_exit() or call sys.exit() yourself right after.
        """
        try:
            paths = [self.db_path, self.db_path + "-wal", self.db_path + "-shm", self.db_path + "-journal"]
            for path in paths:
                if os.path.exists(path):
                    try:
                        size = os.path.getsize(path)
                        with open(path, "r+b") as f:
                            f.write(os.urandom(size))
                            f.flush()
                            os.fsync(f.fileno())
                    except Exception:
                        pass  # even if overwrite fails, still attempt deletion below
                    try:
                        os.remove(path)
                    except Exception:
                        pass

            self._key = None
            self._unlocked = False
            return True, "Vault destroyed. The application should now terminate."
        except Exception as e:
            # Even on unexpected failure, clear memory state — never leave the key resident.
            self._key = None
            self._unlocked = False
            return False, f"Panic wipe encountered an error: {e}"


def panic_wipe_and_exit(vault: "VaultManager") -> None:
    """
    Convenience wrapper for a real running app: performs the full Panic Mode
    sequence including self-termination, exactly as specified. NOT used by
    tests — call vault.panic_wipe() directly there.
    """
    vault.panic_wipe()
    sys.exit(0)
