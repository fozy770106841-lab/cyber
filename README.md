# CipherMaster Pro

An enterprise-grade, zero-knowledge privacy suite written in Python, with a strictly decoupled
architecture: all cryptographic logic lives in `core/` (framework-agnostic, no UI imports),
while `desktop_ui/` (CustomTkinter) and a future `mobile_ui/` (Flet) provide interchangeable
frontends on top of the exact same backend.

## Quick Start

```bash
pip install -r requirements.txt
python main.py
```

That's it — `main.py` auto-detects your platform and launches the Desktop UI. If
`customtkinter` isn't installed yet, it falls back to a fully functional CLI demo mode so you
can still test every cipher.

## Project Structure

```
cipher_master_pro/
├── core/                   # Pure Python logic — NO UI imports allowed here
│   ├── ciphers.py          # 11 classical ciphers + AES-256-GCM + RSA-4096-OAEP
│   ├── file_crypto.py      # Chunked (64KB) file/folder encryption
│   ├── steganography.py    # LSB image steganography (hide text/files in PNGs)
│   ├── database.py         # Zero-Knowledge Vault (SQLite + AES-256-GCM, panic mode)
│   ├── notes.py            # Encrypted Notes (independent of the Vault)
│   ├── password_gen.py     # Password/passphrase generator with entropy meter
│   ├── integrity.py        # SHA-256 file integrity recording & verification
│   ├── shredder.py         # 7-pass (DoD 5220.22-M style) secure file deletion
│   ├── totp.py             # RFC 6238 TOTP/2FA code generator (no external deps)
│   ├── csv_io.py           # Vault CSV import/export (Chrome-format compatible)
│   ├── vault_backup.py     # Double-encrypted .cmvb vault backup/restore
│   ├── vault_pdf_export.py # Password-protected PDF export of vault entries
│   └── workspace.py        # In-app file workspace (import once, work entirely inside the app)
│
├── desktop_ui/             # CustomTkinter desktop frontend
│   ├── app.py               # Main window: sidebar nav, shortcuts, panic hotkey, tray
│   ├── theme.py / i18n.py   # Cyber-Dark palette + EN/AR bilingual engine
│   ├── tray.py               # Optional system tray integration
│   ├── components/           # Shared widgets (GlassCard, NeonButton, Toast, …)
│   └── views/                 # One file per screen (vault, notes, cipher, …)
│
├── mobile_ui/               # Flet mobile frontend — NOT YET BUILT
│
├── assets/
│   ├── locales/             # en.json / ar.json translation strings
│   └── themes/               # cyber_dark.json color tokens
│
├── tests/                   # pytest unit tests for core/
├── build.spec                # PyInstaller spec for standalone .exe packaging
├── build_windows.bat / build_unix.sh
├── requirements.txt
└── main.py                  # Entry point — platform detection + CLI fallback
```

## What's Built (Desktop)

| Feature | Status |
|---|---|
| 11 classical ciphers + AES-256-GCM + RSA-4096-OAEP | ✅ |
| File/Folder encryption (chunked, async) | ✅ |
| In-app Workspace (import once, encrypt/decrypt/hide/reveal stay in-app) | ✅ |
| Steganography (text & files in PNG, optional password) | ✅ |
| Zero-Knowledge Vault (categories, favorites, TOTP/2FA, panic mode) | ✅ |
| Duplicate & weak password detectors | ✅ |
| Soft-delete Trash (30-day retention, restore/purge) | ✅ |
| Master password strength meter at creation | ✅ |
| Audit log viewer | ✅ |
| Encrypted Notes | ✅ |
| Password generator + entropy meter | ✅ |
| File integrity checker (SHA-256) | ✅ |
| Vault backup/restore (double-encrypted) | ✅ |
| Vault → PDF export (password-protected) | ✅ |
| Vault ↔ CSV import/export | ✅ |
| Settings persistence (language, auto-lock duration) | ✅ |
| Real app icon (title bar / taskbar / tray) | ✅ |
| Auto-lock + clipboard auto-clear (TOTP codes included) | ✅ |
| Global Panic Hotkey (Ctrl+Shift+Delete) — works even if Vault tab never opened | ✅ |
| App-wide keyboard shortcuts | ✅ |
| System tray (optional dependency) | ✅ |
| Lazy-loaded screens (faster startup) | ✅ |
| Standalone executable packaging (PyInstaller) | ✅ (untested build — see note below) |
| Secure Shredder (7-pass DoD wipe) | ✅ |
| Bilingual EN/AR with RTL layout mirroring | ✅ |
| **Mobile UI (Flet)** | 🚧 not started |

## Optional Dependencies

The system tray integration (`desktop_ui/tray.py`) needs `pystray`. The app runs fine without
it — the tray icon simply won't appear. To enable it:

```bash
pip install pystray pillow
```

## Running Tests

```bash
pip install pytest
pytest tests/
```

Tests are split one-file-per-module (`tests/test_ciphers.py`,
`tests/test_database.py`, `tests/test_workspace.py`, etc.) rather than
grouped into a single grab-bag file, so it's obvious where to add a test
for any given `core/` module.

## Building a Standalone Executable

To package the app so it runs without Python installed at all:

```bash
pip install pyinstaller
pyinstaller build.spec
```

(or run `build_windows.bat` on Windows / `./build_unix.sh` on macOS/Linux,
which do the same thing). The output appears in `dist/CipherMasterPro/`.

**Note:** `build.spec` was written carefully based on each dependency's
known PyInstaller requirements (customtkinter's bundled theme/font data,
reportlab's font metrics, optional pystray submodules, etc.) but has not
been test-built in a sandboxed environment without internet access. If you
hit a `ModuleNotFoundError` at runtime after building, that almost always
means one more hidden import needs adding to `build.spec` — report the
exact error and it can be patched.

## Security Notes

- The Vault's Panic Password permanently destroys all vault data with **no confirmation and no
  undo** — by design, for emergency use. Test it only with throwaway data.
- CSV export is **plaintext by nature** — the app warns before exporting, but the resulting
  file should be deleted securely (use the Shredder) once you're done with it.
- The Secure Shredder's multi-pass overwrite is most effective on traditional HDDs; modern
  SSDs with wear-leveling/TRIM offer weaker guarantees for any "overwrite in place" approach.
