"""
desktop_ui/i18n.py
====================
Minimal bilingual engine. Loads assets/locales/<lang>.json and exposes:
    t(lang, key)      -> translated string (falls back to English, then to
                          the raw key, so the UI never shows a crash/blank)
    is_rtl(lang)       -> True for Arabic, used by app.py to mirror the
                          sidebar/content layout and right-align labels.

NOTE: Tkinter does not provide real bidi text shaping, so this implements
a *layout-level* RTL (mirrored sidebar position + right-aligned labels)
rather than full Arabic text-shaping. That covers the spec's "flip layout
orientation" requirement without pulling in a heavy third-party shim.
"""

import json
import os

from desktop_ui.resource_path import asset_path

_LOCALES_DIR = asset_path("locales")

# Last-resort fallback if a locale file is missing or malformed.
_FALLBACK_EN = {
    "brand": "CipherMaster\nPro",
    "nav.dashboard": "Dashboard",
    "nav.cipher": "Cipher",
    "nav.vault": "Vault",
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
    """Translate `key` for `lang`. Falls back to English, then to the key itself."""
    data = _load(lang)
    if key in data:
        return data[key]
    return _FALLBACK_EN.get(key, key)


def is_rtl(lang: str) -> bool:
    return lang == "ar"
