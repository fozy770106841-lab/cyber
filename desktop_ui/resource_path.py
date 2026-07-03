"""
desktop_ui/resource_path.py
==============================
Resolves the project root correctly whether the app is running as plain
Python source (`python main.py`) or as a PyInstaller-frozen executable.

WHY THIS IS NEEDED:
    Normal execution: __file__-based paths (e.g.
    `os.path.dirname(os.path.dirname(os.path.abspath(__file__)))` from
    desktop_ui/theme.py) correctly walk up to the project root containing
    assets/.

    PyInstaller --onefile: at runtime the app actually runs from a TEMP
    extraction directory exposed via `sys._MEIPASS`, not from __file__'s
    on-disk location — so the old __file__ math silently points at the
    wrong place and assets/locales/themes/icons fail to load (falling
    back to hardcoded defaults instead of crashing, thanks to the
    Zero-Crash try/except wrapping in theme.py and i18n.py — but the
    user would still see English-only text and the default theme instead
    of their actual customizations).

    PyInstaller --onedir: __file__ still resolves correctly relative to
    the bundled app folder, but using sys._MEIPASS when present is more
    robust and works for either build mode without an if/else needed at
    every call site.
"""

import os
import sys


def get_project_root() -> str:
    """
    Returns the directory that contains assets/, core/, desktop_ui/, etc.
    - Frozen (PyInstaller): sys._MEIPASS (onefile) or the executable's
      own directory (onedir) — both expose the bundled `assets/` folder
      at this same root, because build.spec collects it there explicitly.
    - Normal execution: walks up from this file's location, same as before.
    """
    if getattr(sys, "frozen", False):
        # onefile mode sets _MEIPASS to the temp extraction dir; onedir mode
        # doesn't set it, so fall back to the executable's own directory.
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    # desktop_ui/resource_path.py -> up one level -> project root
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def asset_path(*parts: str) -> str:
    """Convenience: get_project_root() + 'assets' + any extra path parts."""
    return os.path.join(get_project_root(), "assets", *parts)
