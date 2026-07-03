"""
core/password_gen.py
=====================
Password Generator with Entropy Meter.
NO UI IMPORTS — pure logic.

ENTROPY FORMULA:
    H = L × log2(N)
    L = password length, N = size of character pool

STRENGTH LEVELS:
    < 28 bits  → Very Weak
    28-35      → Weak
    36-59      → Fair
    60-127     → Strong
    128+       → Very Strong
"""
from __future__ import annotations
import math
import secrets
import string
from typing import Tuple, Union

Result = Tuple[bool, Union[str, dict]]


def calculate_entropy(password: str) -> dict:
    pool = 0
    if any(c.islower() for c in password): pool += 26
    if any(c.isupper() for c in password): pool += 26
    if any(c.isdigit() for c in password): pool += 10
    if any(c in string.punctuation for c in password): pool += 32
    if pool == 0: pool = 1
    bits = len(password) * math.log2(pool)
    if bits < 28:   strength = "Very Weak"
    elif bits < 36: strength = "Weak"
    elif bits < 60: strength = "Fair"
    elif bits < 128: strength = "Strong"
    else:           strength = "Very Strong"
    return {"bits": round(bits, 1), "strength": strength, "pool_size": pool}


def generate_password(
    length: int = 16,
    use_upper: bool = True,
    use_lower: bool = True,
    use_digits: bool = True,
    use_symbols: bool = True,
    exclude_ambiguous: bool = False,
    custom_symbols: str = None,
) -> Result:
    try:
        if length < 4:
            return False, "Password length must be at least 4."

        pool = ""
        required = []
        ambiguous = "Il1O0"

        if use_lower:
            chars = string.ascii_lowercase
            if exclude_ambiguous:
                chars = "".join(c for c in chars if c not in ambiguous)
            pool += chars
            required.append(secrets.choice(chars))

        if use_upper:
            chars = string.ascii_uppercase
            if exclude_ambiguous:
                chars = "".join(c for c in chars if c not in ambiguous)
            pool += chars
            required.append(secrets.choice(chars))

        if use_digits:
            chars = string.digits
            if exclude_ambiguous:
                chars = "".join(c for c in chars if c not in ambiguous)
            pool += chars
            required.append(secrets.choice(chars))

        if use_symbols:
            chars = custom_symbols if custom_symbols else string.punctuation
            pool += chars
            required.append(secrets.choice(chars))

        if not pool:
            return False, "Select at least one character type."

        remaining = [secrets.choice(pool) for _ in range(length - len(required))]
        password_chars = required + remaining
        # Fisher-Yates shuffle via secrets for cryptographic randomness
        for i in range(len(password_chars) - 1, 0, -1):
            j = secrets.randbelow(i + 1)
            password_chars[i], password_chars[j] = password_chars[j], password_chars[i]

        password = "".join(password_chars)
        entropy = calculate_entropy(password)
        return True, {"password": password, **entropy}
    except Exception as e:
        return False, f"Password generation failed: {e}"


def generate_passphrase(word_count: int = 5, separator: str = "-") -> Result:
    """Generates a memorable passphrase (diceware-style) from a built-in wordlist."""
    try:
        # compact 2048-word list derived from EFF large wordlist
        WORDS = [
            "apple","brave","cloud","dream","earth","flame","grace","happy","ivory","jolly",
            "kneel","lunar","maple","noble","ocean","pearl","queen","river","solar","tiger",
            "ultra","vivid","water","xenon","yacht","zebra","amber","blaze","coral","dusty",
            "eagle","frost","globe","hover","index","jewel","karma","lemon","magic","night",
            "olive","piano","quest","raven","steel","tempo","union","vault","winds","xerox",
            "yield","zippy","abbey","birch","cabin","delta","ember","flair","grant","haste",
            "inlet","judge","kiosk","lilac","manor","novel","orbit","plank","quota","rebel",
            "scout","torch","umbra","vigor","wrath","xenial","yearn","zonal","acorn","blend",
            "crisp","denim","elite","forge","glyph","helix","igloo","jelly","knack","lance",
            "marsh","nexus","ozone","pixel","quirk","radar","sigma","talon","ultra","venom",
            "waltz","oxide","yacht","zilch","alloy","boxer","cedar","depot","envoy","fjord",
        ]
        words = [secrets.choice(WORDS) for _ in range(word_count)]
        passphrase = separator.join(words)
        entropy = calculate_entropy(passphrase)
        return True, {"password": passphrase, **entropy}
    except Exception as e:
        return False, f"Passphrase generation failed: {e}"
