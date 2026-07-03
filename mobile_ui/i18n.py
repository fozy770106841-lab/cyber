"""
mobile_ui/i18n.py
===================
Identical contract to desktop_ui/i18n.py — reads the SAME locale JSON files
under assets/locales/ so the mobile and desktop apps never drift out of
translation sync.
"""

import json
import os

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LOCALES_DIR = os.path.join(_PROJECT_ROOT, "assets", "locales")

_FALLBACK_EN = {
    "brand": "CipherMaster\nPro",
    "nav.dashboard": "Dashboard",
    "nav.cipher": "Cipher",
    "nav.files": "Files",
    "nav.stego": "Steganography",
    "nav.vault": "Vault",
    "nav.notes": "Notes",
    "nav.passwordgen": "Password Gen",
    "nav.integrity": "Integrity",
    "nav.shredder": "Shredder",
    "nav.settings": "Settings",
    "dashboard.title": "Welcome back",
    "dashboard.subtitle": "Your zero-knowledge privacy suite.",
    "settings.title": "Settings",
    "settings.language": "Language",
    "settings.theme": "Theme: Cyber-Dark",
}

_cache: dict = {}


def _load(lang: str) -> dict:
    if lang in _cache:
        return _cache[lang]
    path = os.path.join(_LOCALES_DIR, f"{lang}.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        _cache[lang] = data
        return data
    except Exception:
        return _FALLBACK_EN


def t(lang: str, key: str) -> str:
    data = _load(lang)
    if key in data:
        return data[key]
    return _FALLBACK_EN.get(key, key)


def is_rtl(lang: str) -> bool:
    return lang == "ar"
