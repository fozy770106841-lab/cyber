"""
desktop_ui/theme.py
====================
Design tokens — supports Dark (Cyber) and Light (Day) themes.
Theme switching is done via apply_theme(name) at runtime.
"""

import json
import customtkinter as ctk
from desktop_ui.resource_path import asset_path

_DARK = {
    "bg":       "#0B0F19",
    "surface":  "#1E293B",
    "primary":  "#00FFC2",
    "secondary":"#7C3AED",
    "error":    "#EF4444",
    "text":     "#E2E8F0",
    "text_dim": "#94A3B8",
}

_LIGHT = {
    "bg":       "#F0F4F8",
    "surface":  "#FFFFFF",
    "primary":  "#0070F3",
    "secondary":"#7C3AED",
    "error":    "#DC2626",
    "text":     "#1A202C",
    "text_dim": "#718096",
}

# Active palette — mutable so apply_theme() can swap it in place
COLORS: dict = dict(_DARK)

FONT_FAMILY  = "Segoe UI"
RADIUS_LARGE = 20
RADIUS_MED   = 14
PAD          = 18

_current_theme = "dark"


def current_theme() -> str:
    return _current_theme


def apply_theme(name: str) -> None:
    """Switch between 'dark' and 'light' at runtime. Call before or after root creation."""
    global _current_theme
    _current_theme = name
    palette = _LIGHT if name == "light" else _DARK
    COLORS.update(palette)
    mode = "light" if name == "light" else "dark"
    ctk.set_appearance_mode(mode)


def apply_global_theme() -> None:
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("dark-blue")
