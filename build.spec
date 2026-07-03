# -*- mode: python ; coding: utf-8 -*-
"""
build.spec
===========
PyInstaller spec for CipherMaster Pro — produces a single standalone
executable that bundles Python + all dependencies, so end users can run
the app without installing Python or any pip packages.

USAGE:
    pip install pyinstaller
    pyinstaller build.spec

    Output appears in dist/CipherMasterPro/ (one-folder build, the default
    below) or dist/CipherMasterPro.exe if you switch to --onefile (see the
    ONEFILE flag below).

NOTE: This spec was written carefully based on each dependency's known
PyInstaller quirks, but has NOT been test-built in the environment that
authored it (no internet access to install PyInstaller there). Please
build it yourself and report back the exact error text if you hit a
"ModuleNotFoundError" or "No module named X" at runtime — that almost
always means one more hidden import needs to be added below.
"""

import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None
PROJECT_ROOT = os.path.abspath(".")

# Set to True for a single-file .exe (slower to start, easier to distribute).
# Set to False for a one-folder build (faster startup, easier to debug).
ONEFILE = False

# ──────────────────────────────────────────────────────────────────────────
# DATA FILES — our own assets, plus each dependency's internal data files
# that PyInstaller's static analysis can't discover on its own.
# ──────────────────────────────────────────────────────────────────────────
datas = [
    (os.path.join(PROJECT_ROOT, "assets"), "assets"),
]

# customtkinter ships its own theme JSONs and font files internally — these
# are NOT regular Python modules, so PyInstaller won't find them unless we
# explicitly collect the package's data files.
datas += collect_data_files("customtkinter")

# reportlab keeps some font metrics / encoding data as package data too.
datas += collect_data_files("reportlab")

# ──────────────────────────────────────────────────────────────────────────
# HIDDEN IMPORTS — modules that are imported dynamically (via importlib,
# plugin systems, or lazy backend selection) rather than with a plain
# top-level `import`, so PyInstaller's static analyzer can miss them.
# ──────────────────────────────────────────────────────────────────────────
hiddenimports = []

# cryptography's backend is implemented in a compiled Rust extension that's
# sometimes loaded in a way PyInstaller's analyzer doesn't fully trace.
hiddenimports += collect_submodules("cryptography")

# reportlab dynamically imports some PDF encoding/font submodules.
hiddenimports += collect_submodules("reportlab")

# Pillow plugin system (image format support) loads format plugins lazily.
hiddenimports += ["PIL._tkinter_finder"]

# pystray is OPTIONAL (see desktop_ui/tray.py) — only collect its submodules
# if it's actually installed, so this spec still works for users who skip it.
try:
    import pystray  # noqa: F401
    hiddenimports += collect_submodules("pystray")
except ImportError:
    pass

a = Analysis(
    ["main.py"],
    pathex=[PROJECT_ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

icon_path = os.path.join(PROJECT_ROOT, "assets", "icons", "app_icon.ico")

if ONEFILE:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.zipfiles,
        a.datas,
        [],
        name="CipherMasterPro",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=False,           # GUI app — no console window
        icon=icon_path if os.path.exists(icon_path) else None,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="CipherMasterPro",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        console=False,           # GUI app — no console window
        icon=icon_path if os.path.exists(icon_path) else None,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.zipfiles,
        a.datas,
        strip=False,
        upx=True,
        upx_exclude=[],
        name="CipherMasterPro",
    )
