"""
core/vault_backup.py
=====================
Vault Backup & Restore. NO UI IMPORTS.

Exports the raw vault.db file (which is already internally encrypted with
the master password's derived key) wrapped in an OUTER layer of AES-256-GCM
encryption keyed by a separate backup password. This means a stolen backup
file is useless without BOTH the backup password (to unwrap the outer
layer) AND the original master password (to actually unlock the vault data
inside it after restoring).

BACKUP FILE FORMAT (".cmvb" — CipherMaster Vault Backup):
    [4]  magic       b"CMVB"
    [1]  version     1
    [16] salt
    [4]  iterations  (uint32 BE)
    [12] nonce
    [..] ciphertext  (AES-256-GCM of the raw vault.db bytes, tag included)
"""
from __future__ import annotations

import os
import struct
from typing import Tuple, Union

from core.ciphers import aes_gcm_decrypt_bytes, aes_gcm_encrypt_bytes, derive_key_pbkdf2

Result = Tuple[bool, Union[str, dict]]
MAGIC = b"CMVB"
VERSION = 1


def export_vault(db_path: str, backup_path: str, backup_password: str) -> Result:
    try:
        if not os.path.isfile(db_path):
            return False, f"Vault database not found: {db_path}"
        if not backup_password or len(backup_password) < 4:
            return False, "Backup password must be at least 4 characters."

        with open(db_path, "rb") as f:
            raw = f.read()

        ok, derived = derive_key_pbkdf2(backup_password)
        if not ok:
            return False, derived
        key, salt, iterations = derived["key"], derived["salt"], derived["iterations"]

        ok2, enc = aes_gcm_encrypt_bytes(raw, key)
        if not ok2:
            return False, enc

        with open(backup_path, "wb") as f:
            f.write(MAGIC)
            f.write(struct.pack(">B", VERSION))
            f.write(salt)
            f.write(struct.pack(">I", iterations))
            f.write(enc["nonce"])
            f.write(enc["ciphertext"])

        return True, {"backup_path": backup_path, "size_bytes": len(raw)}
    except Exception as e:
        return False, f"Vault export failed: {e}"


def restore_vault(backup_path: str, target_db_path: str, backup_password: str, overwrite: bool = False) -> Result:
    try:
        if not os.path.isfile(backup_path):
            return False, f"Backup file not found: {backup_path}"
        if os.path.exists(target_db_path) and not overwrite:
            return False, (
                f"A vault database already exists at {target_db_path}. "
                f"Enable overwrite or choose a different location."
            )

        with open(backup_path, "rb") as f:
            data = f.read()

        if data[:4] != MAGIC:
            return False, "Not a valid CipherMaster Pro vault backup file."
        version = data[4]
        if version > VERSION:
            return False, f"This backup was created with a newer, unsupported format (v{version})."

        salt = data[5:21]
        (iterations,) = struct.unpack(">I", data[21:25])
        nonce = data[25:37]
        ciphertext = data[37:]

        ok, derived = derive_key_pbkdf2(backup_password, salt=salt, iterations=iterations)
        if not ok:
            return False, derived

        ok2, plaintext = aes_gcm_decrypt_bytes(ciphertext, derived["key"], nonce)
        if not ok2:
            return False, "Wrong backup password, or the backup file is corrupted/tampered."

        os.makedirs(os.path.dirname(target_db_path) or ".", exist_ok=True)
        with open(target_db_path, "wb") as f:
            f.write(plaintext)

        return True, {"restored_path": target_db_path, "size_bytes": len(plaintext)}
    except Exception as e:
        return False, f"Vault restore failed: {e}"


def peek_backup_info(backup_path: str) -> Result:
    """Reads just the header (no password needed) to confirm it's a valid backup before prompting for a password."""
    try:
        with open(backup_path, "rb") as f:
            header = f.read(25)
        if len(header) < 25 or header[:4] != MAGIC:
            return False, "Not a valid CipherMaster Pro vault backup file."
        version = header[4]
        return True, {"version": version, "valid": True}
    except Exception as e:
        return False, f"Failed to read backup header: {e}"
