"""
mobile_ui/theme.py
====================
Cyber-Dark color tokens for the Flet mobile app — kept in sync with
desktop_ui/theme.py and assets/themes/cyber_dark.json so both frontends
look like the same product. Flet uses plain hex strings for colors, so
there's no need for the JSON-loading indirection the desktop side uses.
"""

import json
import os

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_THEME_PATH = os.path.join(_PROJECT_ROOT, "assets", "themes", "cyber_dark.json")

_DEFAULT_COLORS = {
    "bg": "#0B0F19",
    "surface": "#1E293B",
    "primary": "#00FFC2",
    "secondary": "#7C3AED",
    "error": "#EF4444",
    "text": "#E2E8F0",
    "text_dim": "#94A3B8",
}


def _load_colors() -> dict:
    try:
        with open(_THEME_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        merged = dict(_DEFAULT_COLORS)
        merged.update(data.get("colors", {}))
        return merged
    except Exception:
        return dict(_DEFAULT_COLORS)


COLORS = _load_colors()

RADIUS_LARGE = 20
RADIUS_MED = 14
PAD = 16
