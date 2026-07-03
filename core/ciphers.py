"""
core/ciphers.py
================
Pure Python cryptographic logic for CipherMaster Pro.
NO UI IMPORTS ALLOWED IN THIS FILE — this module must remain framework-agnostic
so it can be shared identically between desktop_ui (CustomTkinter) and
mobile_ui (Flet).

Every public function follows the Zero-Crash Architecture contract:
    returns Tuple[bool, str | bytes | dict]
    -> (True, result)   on success
    -> (False, "error message") on failure

Classical ciphers included (11):
    1. Caesar
    2. ROT13
    3. Atbash
    4. Vigenere
    5. Affine
    6. Rail Fence
    7. Playfair
    8. Polybius Square
    9. Beaufort
    10. Autokey
    11. Simple Monoalphabetic Substitution

Modern cryptography included:
    - AES-256-GCM (authenticated symmetric encryption)
    - RSA-4096-OAEP (asymmetric key exchange simulation)
    - PBKDF2HMAC-SHA256 key derivation (used by database.py / file_crypto.py)
"""

from __future__ import annotations

import base64
import math
import os
import string
from typing import Tuple, Union

from cryptography.hazmat.primitives import hashes, padding as sym_padding
from cryptography.hazmat.primitives.asymmetric import rsa, padding as asym_padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import serialization

Result = Tuple[bool, Union[str, bytes, dict]]

ALPHABET = string.ascii_uppercase
ALPHABET_LEN = 26


# ──────────────────────────────────────────────────────────────────────────
# INTERNAL HELPERS
# ──────────────────────────────────────────────────────────────────────────

def _clean_text(text: str, keep_spaces: bool = False) -> str:
    """Uppercase the text and strip non-alphabetic characters (unless spaces kept)."""
    if keep_spaces:
        return "".join(ch.upper() if ch.isalpha() else ch for ch in text)
    return "".join(ch.upper() for ch in text if ch.isalpha())


def _validate_alpha_key(key: str) -> bool:
    return bool(key) and key.isalpha()


def _egcd(a: int, b: int) -> Tuple[int, int, int]:
    """Extended Euclidean Algorithm — needed for the Affine cipher's modular inverse."""
    if a == 0:
        return (b, 0, 1)
    g, x1, y1 = _egcd(b % a, a)
    return (g, y1 - (b // a) * x1, x1)


def _mod_inverse(a: int, m: int) -> int:
    g, x, _ = _egcd(a, m)
    if g != 1:
        raise ValueError("modular inverse does not exist for the chosen Affine key")
    return x % m


# ──────────────────────────────────────────────────────────────────────────
# 1. CAESAR CIPHER
# ──────────────────────────────────────────────────────────────────────────

def caesar_encrypt(text: str, shift: int) -> Result:
    try:
        shift = shift % ALPHABET_LEN
        result = "".join(
            chr((ord(ch.upper()) - 65 + shift) % ALPHABET_LEN + 65) if ch.isalpha() else ch
            for ch in text
        )
        return True, result
    except Exception as e:
        return False, f"Caesar encryption failed: {e}"


def caesar_decrypt(text: str, shift: int) -> Result:
    return caesar_encrypt(text, -shift)


# ──────────────────────────────────────────────────────────────────────────
# 2. ROT13 (special-case Caesar, kept separate for UI clarity)
# ──────────────────────────────────────────────────────────────────────────

def rot13(text: str) -> Result:
    try:
        result = "".join(
            chr((ord(ch.upper()) - 65 + 13) % ALPHABET_LEN + 65) if ch.isalpha() else ch
            for ch in text
        )
        return True, result
    except Exception as e:
        return False, f"ROT13 failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# 3. ATBASH CIPHER
# ──────────────────────────────────────────────────────────────────────────

def atbash(text: str) -> Result:
    try:
        result = "".join(
            chr(90 - (ord(ch.upper()) - 65)) if ch.isalpha() else ch
            for ch in text
        )
        return True, result
    except Exception as e:
        return False, f"Atbash failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# 4. VIGENERE CIPHER
# ──────────────────────────────────────────────────────────────────────────

def vigenere_encrypt(text: str, key: str) -> Result:
    try:
        if not _validate_alpha_key(key):
            return False, "Vigenere key must be a non-empty alphabetic string."
        key = key.upper()
        result = []
        k_idx = 0
        for ch in text:
            if ch.isalpha():
                shift = ord(key[k_idx % len(key)]) - 65
                base = 65 if ch.isupper() else 97
                result.append(chr((ord(ch) - base + shift) % ALPHABET_LEN + base))
                k_idx += 1
            else:
                result.append(ch)
        return True, "".join(result)
    except Exception as e:
        return False, f"Vigenere encryption failed: {e}"


def vigenere_decrypt(text: str, key: str) -> Result:
    try:
        if not _validate_alpha_key(key):
            return False, "Vigenere key must be a non-empty alphabetic string."
        key = key.upper()
        result = []
        k_idx = 0
        for ch in text:
            if ch.isalpha():
                shift = ord(key[k_idx % len(key)]) - 65
                base = 65 if ch.isupper() else 97
                result.append(chr((ord(ch) - base - shift) % ALPHABET_LEN + base))
                k_idx += 1
            else:
                result.append(ch)
        return True, "".join(result)
    except Exception as e:
        return False, f"Vigenere decryption failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# 5. AFFINE CIPHER  (E(x) = (a*x + b) mod 26)
# ──────────────────────────────────────────────────────────────────────────

def affine_encrypt(text: str, a: int, b: int) -> Result:
    try:
        if math.gcd(a, ALPHABET_LEN) != 1:
            return False, "'a' must be coprime with 26 for the Affine cipher to be invertible."
        result = "".join(
            chr((a * (ord(ch.upper()) - 65) + b) % ALPHABET_LEN + 65) if ch.isalpha() else ch
            for ch in text
        )
        return True, result
    except Exception as e:
        return False, f"Affine encryption failed: {e}"


def affine_decrypt(text: str, a: int, b: int) -> Result:
    try:
        a_inv = _mod_inverse(a, ALPHABET_LEN)
        result = "".join(
            chr((a_inv * ((ord(ch.upper()) - 65) - b)) % ALPHABET_LEN + 65) if ch.isalpha() else ch
            for ch in text
        )
        return True, result
    except Exception as e:
        return False, f"Affine decryption failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# 6. RAIL FENCE CIPHER
# ──────────────────────────────────────────────────────────────────────────

def railfence_encrypt(text: str, rails: int) -> Result:
    try:
        if rails < 2:
            return False, "Rail Fence requires at least 2 rails."
        fence = [[] for _ in range(rails)]
        rail, direction = 0, 1
        for ch in text:
            fence[rail].append(ch)
            rail += direction
            if rail == rails - 1 or rail == 0:
                direction *= -1
        return True, "".join("".join(row) for row in fence)
    except Exception as e:
        return False, f"Rail Fence encryption failed: {e}"


def railfence_decrypt(text: str, rails: int) -> Result:
    try:
        if rails < 2:
            return False, "Rail Fence requires at least 2 rails."
        pattern = []
        rail, direction = 0, 1
        for _ in text:
            pattern.append(rail)
            rail += direction
            if rail == rails - 1 or rail == 0:
                direction *= -1
        order = sorted(range(len(text)), key=lambda i: pattern[i])
        result = [""] * len(text)
        for pos, idx in zip(order, range(len(text))):
            result[pos] = text[idx]
        return True, "".join(result)
    except Exception as e:
        return False, f"Rail Fence decryption failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# 7. PLAYFAIR CIPHER
# ──────────────────────────────────────────────────────────────────────────

def _playfair_grid(key: str) -> list:
    key = "".join(dict.fromkeys((key.upper() + ALPHABET).replace("J", "I")))
    key = [ch for ch in key if ch.isalpha()]
    seen = []
    for ch in key:
        if ch not in seen:
            seen.append(ch)
    return [seen[i:i + 5] for i in range(0, 25, 5)]


def _playfair_locate(grid: list, ch: str) -> Tuple[int, int]:
    for r, row in enumerate(grid):
        if ch in row:
            return r, row.index(ch)
    raise ValueError(f"Character '{ch}' not found in Playfair grid.")


def _playfair_digraphs(text: str) -> list:
    text = "".join(ch for ch in text.upper() if ch.isalpha()).replace("J", "I")
    digraphs = []
    i = 0
    while i < len(text):
        a = text[i]
        b = text[i + 1] if i + 1 < len(text) else "X"
        if a == b:
            digraphs.append((a, "X"))
            i += 1
        else:
            digraphs.append((a, b))
            i += 2
    return digraphs


def playfair_encrypt(text: str, key: str) -> Result:
    try:
        if not _validate_alpha_key(key):
            return False, "Playfair key must be a non-empty alphabetic string."
        grid = _playfair_grid(key)
        result = []
        for a, b in _playfair_digraphs(text):
            ra, ca = _playfair_locate(grid, a)
            rb, cb = _playfair_locate(grid, b)
            if ra == rb:
                result.append(grid[ra][(ca + 1) % 5])
                result.append(grid[rb][(cb + 1) % 5])
            elif ca == cb:
                result.append(grid[(ra + 1) % 5][ca])
                result.append(grid[(rb + 1) % 5][cb])
            else:
                result.append(grid[ra][cb])
                result.append(grid[rb][ca])
        return True, "".join(result)
    except Exception as e:
        return False, f"Playfair encryption failed: {e}"


def playfair_decrypt(text: str, key: str) -> Result:
    try:
        if not _validate_alpha_key(key):
            return False, "Playfair key must be a non-empty alphabetic string."
        grid = _playfair_grid(key)
        if len(text) % 2 != 0:
            return False, "Playfair ciphertext length must be even."
        result = []
        for i in range(0, len(text), 2):
            a, b = text[i].upper(), text[i + 1].upper()
            ra, ca = _playfair_locate(grid, a)
            rb, cb = _playfair_locate(grid, b)
            if ra == rb:
                result.append(grid[ra][(ca - 1) % 5])
                result.append(grid[rb][(cb - 1) % 5])
            elif ca == cb:
                result.append(grid[(ra - 1) % 5][ca])
                result.append(grid[(rb - 1) % 5][cb])
            else:
                result.append(grid[ra][cb])
                result.append(grid[rb][ca])
        return True, "".join(result)
    except Exception as e:
        return False, f"Playfair decryption failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# 8. POLYBIUS SQUARE CIPHER
# ──────────────────────────────────────────────────────────────────────────

def polybius_encrypt(text: str) -> Result:
    try:
        grid = [list(ALPHABET[i:i + 5]) for i in range(0, 25, 5)]
        grid[4].insert(4, "Z")  # I/J merged historically; here Z just appended for completeness
        coord_map = {}
        for r in range(5):
            for c, ch in enumerate(grid[r][:5]):
                coord_map[ch] = f"{r + 1}{c + 1}"
        cleaned = _clean_text(text).replace("J", "I")
        result = " ".join(coord_map.get(ch, "??") for ch in cleaned)
        return True, result
    except Exception as e:
        return False, f"Polybius encryption failed: {e}"


def polybius_decrypt(text: str) -> Result:
    try:
        grid = [list(ALPHABET[i:i + 5]) for i in range(0, 25, 5)]
        pairs = text.split()
        result = []
        for pair in pairs:
            if len(pair) != 2 or not pair.isdigit():
                return False, f"Invalid Polybius coordinate pair: '{pair}'"
            r, c = int(pair[0]) - 1, int(pair[1]) - 1
            if not (0 <= r < 5 and 0 <= c < 5):
                return False, f"Coordinate out of range: '{pair}'"
            result.append(grid[r][c])
        return True, "".join(result)
    except Exception as e:
        return False, f"Polybius decryption failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# 9. BEAUFORT CIPHER  (reciprocal: same function encrypts and decrypts)
# ──────────────────────────────────────────────────────────────────────────

def beaufort_cipher(text: str, key: str) -> Result:
    try:
        if not _validate_alpha_key(key):
            return False, "Beaufort key must be a non-empty alphabetic string."
        key = key.upper()
        result = []
        k_idx = 0
        for ch in text:
            if ch.isalpha():
                k = ord(key[k_idx % len(key)]) - 65
                p = ord(ch.upper()) - 65
                result.append(chr((k - p) % ALPHABET_LEN + 65))
                k_idx += 1
            else:
                result.append(ch)
        return True, "".join(result)
    except Exception as e:
        return False, f"Beaufort cipher failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# 10. AUTOKEY CIPHER
# ──────────────────────────────────────────────────────────────────────────

def autokey_encrypt(text: str, key: str) -> Result:
    try:
        if not _validate_alpha_key(key):
            return False, "Autokey primer must be a non-empty alphabetic string."
        letters_only = [ch for ch in text if ch.isalpha()]
        full_key = (key.upper() + "".join(letters_only))[:len(letters_only)]
        result = []
        k_idx = 0
        for ch in text:
            if ch.isalpha():
                shift = ord(full_key[k_idx]) - 65
                base = 65 if ch.isupper() else 97
                result.append(chr((ord(ch) - base + shift) % ALPHABET_LEN + base))
                k_idx += 1
            else:
                result.append(ch)
        return True, "".join(result)
    except Exception as e:
        return False, f"Autokey encryption failed: {e}"


def autokey_decrypt(text: str, key: str) -> Result:
    try:
        if not _validate_alpha_key(key):
            return False, "Autokey primer must be a non-empty alphabetic string."
        plain_letters = []
        running_key = list(key.upper())
        k_idx = 0
        result = []
        for ch in text:
            if ch.isalpha():
                shift = ord(running_key[k_idx]) - 65
                base = 65 if ch.isupper() else 97
                p_ch = chr((ord(ch) - base - shift) % ALPHABET_LEN + base)
                result.append(p_ch)
                running_key.append(p_ch.upper())
                k_idx += 1
            else:
                result.append(ch)
        return True, "".join(result)
    except Exception as e:
        return False, f"Autokey decryption failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# 11. MONOALPHABETIC SUBSTITUTION CIPHER
# ──────────────────────────────────────────────────────────────────────────

def substitution_encrypt(text: str, key_alphabet: str) -> Result:
    try:
        key_alphabet = key_alphabet.upper()
        if len(key_alphabet) != 26 or len(set(key_alphabet)) != 26 or not key_alphabet.isalpha():
            return False, "Substitution key must contain all 26 unique letters."
        mapping = dict(zip(ALPHABET, key_alphabet))
        result = "".join(
            mapping[ch.upper()] if ch.isalpha() and ch.upper() in mapping else ch
            for ch in text
        )
        return True, result
    except Exception as e:
        return False, f"Substitution encryption failed: {e}"


def substitution_decrypt(text: str, key_alphabet: str) -> Result:
    try:
        key_alphabet = key_alphabet.upper()
        if len(key_alphabet) != 26 or len(set(key_alphabet)) != 26 or not key_alphabet.isalpha():
            return False, "Substitution key must contain all 26 unique letters."
        mapping = dict(zip(key_alphabet, ALPHABET))
        result = "".join(
            mapping[ch.upper()] if ch.isalpha() and ch.upper() in mapping else ch
            for ch in text
        )
        return True, result
    except Exception as e:
        return False, f"Substitution decryption failed: {e}"


# ══════════════════════════════════════════════════════════════════════════
# MODERN CRYPTOGRAPHY — AES-256-GCM
# ══════════════════════════════════════════════════════════════════════════

def derive_key_pbkdf2(password: str, salt: bytes = None, iterations: int = 100_000) -> Result:
    """
    Derives a 32-byte AES-256 key from a master password.
    Returns dict: {"key": bytes, "salt": bytes, "iterations": int}
    Shared by file_crypto.py and database.py for the Zero-Knowledge Vault.
    """
    try:
        if salt is None:
            salt = os.urandom(16)
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,  # 32 bytes = 256 bits for AES-256
            salt=salt,
            iterations=iterations,
        )
        key = kdf.derive(password.encode("utf-8"))
        return True, {"key": key, "salt": salt, "iterations": iterations}
    except Exception as e:
        return False, f"Key derivation failed: {e}"


def aes_gcm_encrypt_text(plaintext: str, password: str) -> Result:
    """
    Encrypts a text string with AES-256-GCM.
    Output is a single base64 string packing: salt(16) | nonce(12) | tag+ciphertext
    so it's easy to store/copy in the desktop or mobile UI text fields.
    """
    try:
        salt = os.urandom(16)
        ok, derived = derive_key_pbkdf2(password, salt)
        if not ok:
            return False, derived
        key = derived["key"]
        nonce = os.urandom(12)  # 12-byte nonce/IV recommended for GCM
        aesgcm = AESGCM(key)
        # AESGCM.encrypt appends the 16-byte auth tag to the ciphertext automatically
        ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
        packed = salt + nonce + ciphertext
        return True, base64.b64encode(packed).decode("utf-8")
    except Exception as e:
        return False, f"AES-GCM encryption failed: {e}"


def aes_gcm_decrypt_text(encoded_blob: str, password: str) -> Result:
    """Reverses aes_gcm_encrypt_text. Returns plaintext string on success."""
    try:
        raw = base64.b64decode(encoded_blob)
        if len(raw) < 16 + 12 + 16:
            return False, "Ciphertext blob is malformed or truncated."
        salt, nonce, ciphertext = raw[:16], raw[16:28], raw[28:]
        ok, derived = derive_key_pbkdf2(password, salt)
        if not ok:
            return False, derived
        key = derived["key"]
        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
        return True, plaintext.decode("utf-8")
    except Exception as e:
        # Wrong password / tampered data both raise InvalidTag — surface as a clean error
        return False, "Decryption failed: wrong password or corrupted/tampered data."


def aes_gcm_encrypt_bytes(data: bytes, key: bytes) -> Result:
    """
    Low-level raw-bytes encryptor used by file_crypto.py for chunked file streaming.
    Caller supplies an already-derived 32-byte key (see derive_key_pbkdf2).
    Returns dict: {"nonce": bytes, "ciphertext": bytes}
    """
    try:
        nonce = os.urandom(12)
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(nonce, data, None)
        return True, {"nonce": nonce, "ciphertext": ciphertext}
    except Exception as e:
        return False, f"AES-GCM byte encryption failed: {e}"


def aes_gcm_decrypt_bytes(ciphertext: bytes, key: bytes, nonce: bytes) -> Result:
    """Low-level raw-bytes decryptor counterpart used by file_crypto.py."""
    try:
        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
        return True, plaintext
    except Exception:
        return False, "Decryption failed: wrong key/nonce or corrupted/tampered data."


# ══════════════════════════════════════════════════════════════════════════
# MODERN CRYPTOGRAPHY — RSA-4096 + OAEP
# ══════════════════════════════════════════════════════════════════════════

def rsa_generate_keypair() -> Result:
    """
    Generates an RSA-4096 keypair for the 'secure key exchange simulation' feature.
    Returns dict: {"private_pem": bytes, "public_pem": bytes}
    NOTE: 4096-bit generation is CPU-intensive — call this from a worker thread
    in the UI layer, never on the main/UI thread.
    """
    try:
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=4096)
        public_key = private_key.public_key()

        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        public_pem = public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        return True, {"private_pem": private_pem, "public_pem": public_pem}
    except Exception as e:
        return False, f"RSA keypair generation failed: {e}"


def rsa_encrypt(plaintext: str, public_pem: bytes) -> Result:
    """
    Encrypts a short message (e.g. a symmetric session key) using RSA-OAEP(SHA-256).
    NOTE: RSA cannot encrypt large payloads directly — for files, generate an AES
    key, encrypt the file with AES-GCM, then RSA-encrypt only the AES key.
    """
    try:
        public_key = serialization.load_pem_public_key(public_pem)
        ciphertext = public_key.encrypt(
            plaintext.encode("utf-8"),
            asym_padding.OAEP(
                mgf=asym_padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
        return True, base64.b64encode(ciphertext).decode("utf-8")
    except Exception as e:
        return False, f"RSA encryption failed: {e}"


def rsa_decrypt(encoded_ciphertext: str, private_pem: bytes) -> Result:
    try:
        private_key = serialization.load_pem_private_key(private_pem, password=None)
        ciphertext = base64.b64decode(encoded_ciphertext)
        plaintext = private_key.decrypt(
            ciphertext,
            asym_padding.OAEP(
                mgf=asym_padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
        return True, plaintext.decode("utf-8")
    except Exception as e:
        return False, f"RSA decryption failed: {e}"


# ──────────────────────────────────────────────────────────────────────────
# REGISTRY — used by the UI layers to populate the "Cipher View" dropdown
# without hard-coding cipher names in two separate frontends.
# ──────────────────────────────────────────────────────────────────────────

CIPHER_REGISTRY = {
    "caesar":        {"label": "Caesar Cipher",        "needs_key": "int",   "category": "classical"},
    "rot13":         {"label": "ROT13",                "needs_key": None,    "category": "classical"},
    "atbash":        {"label": "Atbash",                "needs_key": None,    "category": "classical"},
    "vigenere":      {"label": "Vigenère Cipher",       "needs_key": "alpha", "category": "classical"},
    "affine":        {"label": "Affine Cipher",         "needs_key": "a,b",   "category": "classical"},
    "railfence":     {"label": "Rail Fence Cipher",     "needs_key": "int",   "category": "classical"},
    "playfair":      {"label": "Playfair Cipher",       "needs_key": "alpha", "category": "classical"},
    "polybius":      {"label": "Polybius Square",       "needs_key": None,    "category": "classical"},
    "beaufort":      {"label": "Beaufort Cipher",       "needs_key": "alpha", "category": "classical"},
    "autokey":       {"label": "Autokey Cipher",        "needs_key": "alpha", "category": "classical"},
    "substitution":  {"label": "Monoalphabetic Subst.", "needs_key": "alpha26", "category": "classical"},
    "aes256gcm":      {"label": "AES-256-GCM",          "needs_key": "password", "category": "modern"},
    "rsa4096":        {"label": "RSA-4096-OAEP",        "needs_key": "keypair",  "category": "modern"},
}


# ──────────────────────────────────────────────────────────────────────────
# UNIFIED DISPATCHER
# ──────────────────────────────────────────────────────────────────────────
# Lets ANY frontend (CLI, desktop_ui, mobile_ui) call one function instead of
# re-implementing per-cipher routing logic three times. RSA is intentionally
# excluded — it needs keypair generation/state management that belongs in
# the UI layer, not a single stateless call.

def run_cipher(cipher_key: str, action: str, text: str, **kwargs) -> Result:
    """
    cipher_key : one of the keys in CIPHER_REGISTRY (except 'rsa4096')
    action     : "encrypt" or "decrypt" (ignored by reciprocal ciphers)
    kwargs     : cipher-specific parameters, e.g. shift=3, key="LEMON",
                 a=5, b=8, rails=3, password="..."
    """
    try:
        action = action.lower()

        if cipher_key == "caesar":
            shift = int(kwargs.get("shift", 3))
            return caesar_encrypt(text, shift) if action == "encrypt" else caesar_decrypt(text, shift)

        elif cipher_key == "rot13":
            return rot13(text)

        elif cipher_key == "atbash":
            return atbash(text)

        elif cipher_key == "vigenere":
            key = kwargs.get("key", "")
            return vigenere_encrypt(text, key) if action == "encrypt" else vigenere_decrypt(text, key)

        elif cipher_key == "affine":
            a = int(kwargs.get("a", 5))
            b = int(kwargs.get("b", 8))
            return affine_encrypt(text, a, b) if action == "encrypt" else affine_decrypt(text, a, b)

        elif cipher_key == "railfence":
            rails = int(kwargs.get("rails", 3))
            return railfence_encrypt(text, rails) if action == "encrypt" else railfence_decrypt(text, rails)

        elif cipher_key == "playfair":
            key = kwargs.get("key", "")
            return playfair_encrypt(text, key) if action == "encrypt" else playfair_decrypt(text, key)

        elif cipher_key == "polybius":
            return polybius_encrypt(text) if action == "encrypt" else polybius_decrypt(text)

        elif cipher_key == "beaufort":
            key = kwargs.get("key", "")
            return beaufort_cipher(text, key)  # reciprocal: same call both ways

        elif cipher_key == "autokey":
            key = kwargs.get("key", "")
            return autokey_encrypt(text, key) if action == "encrypt" else autokey_decrypt(text, key)

        elif cipher_key == "substitution":
            key = kwargs.get("key", "")
            return substitution_encrypt(text, key) if action == "encrypt" else substitution_decrypt(text, key)

        elif cipher_key == "aes256gcm":
            password = kwargs.get("password", "")
            return aes_gcm_encrypt_text(text, password) if action == "encrypt" else aes_gcm_decrypt_text(text, password)

        else:
            return False, f"Unknown or unsupported cipher key for run_cipher(): '{cipher_key}'"

    except ValueError as e:
        return False, f"Invalid parameter for '{cipher_key}': {e}"
    except Exception as e:
        return False, f"Dispatcher error: {e}"
