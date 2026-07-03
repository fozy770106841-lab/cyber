"""
desktop_ui/tray.py
====================
System Tray integration. Requires the optional `pystray` and `Pillow`
packages (`pip install pystray pillow`). If they're not installed, every
function here becomes a safe no-op — the app must run perfectly fine
without a tray icon (Zero-Crash Architecture: an optional feature missing
its dependency should never break the rest of the app).

BEHAVIOR:
    - Minimizing the main window hides it to the tray instead of the taskbar.
    - The tray icon's menu offers: Show, Lock Vault Now, Quit.
    - Right-clicking (or the platform's default tray interaction) shows the menu.
"""

import os
import threading

try:
    import pystray
    from PIL import Image, ImageDraw
    TRAY_AVAILABLE = True
except ImportError:
    TRAY_AVAILABLE = False


def _build_icon_image():
    """
    Loads the project's real app icon (assets/icons/app_icon.png) for the
    tray. Falls back to drawing a simple padlock glyph if that file is
    missing for any reason — the tray must never fail to start just
    because an asset is absent.
    """
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    icon_path = os.path.join(project_root, "assets", "icons", "app_icon.png")
    try:
        return Image.open(icon_path)
    except Exception:
        return _draw_fallback_icon()


def _draw_fallback_icon():
    size = 64
    img = Image.new("RGBA", (size, size), (11, 15, 25, 255))  # matches COLORS["bg"]
    draw = ImageDraw.Draw(img)
    accent = (0, 255, 194, 255)  # matches COLORS["primary"]
    draw.rounded_rectangle([16, 28, 48, 54], radius=6, fill=accent)
    draw.arc([20, 10, 44, 38], start=180, end=360, fill=accent, width=5)
    return img


class TrayManager:
    """Wraps a pystray.Icon running on its own thread. Safe to instantiate
    even if pystray isn't installed — just won't do anything in that case."""

    def __init__(self, app):
        self.app = app  # the CipherMasterApp (CTk root) instance
        self._icon = None
        self._thread = None

    def is_available(self) -> bool:
        return TRAY_AVAILABLE

    def start(self) -> None:
        if not TRAY_AVAILABLE:
            return
        try:
            menu = pystray.Menu(
                pystray.MenuItem("Show CipherMaster Pro", self._on_show, default=True),
                pystray.MenuItem("Lock Vault Now", self._on_lock_vault),
                pystray.MenuItem("Quit", self._on_quit),
            )
            self._icon = pystray.Icon("ciphermaster_pro", _build_icon_image(), "CipherMaster Pro", menu)
            self._thread = threading.Thread(target=self._icon.run, daemon=True)
            self._thread.start()
        except Exception:
            self._icon = None  # tray failed to start — app continues normally without it

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Tray menu callbacks — these run on pystray's own thread, so any
    # Tkinter interaction must be marshaled back via app.after(0, ...).
    # ------------------------------------------------------------------
    def _on_show(self, icon=None, item=None) -> None:
        try:
            self.app.after(0, self.app.deiconify)
            self.app.after(0, self.app.lift)
        except Exception:
            pass

    def _on_lock_vault(self, icon=None, item=None) -> None:
        try:
            self.app.after(0, self.app.lock_vault_from_tray)
        except Exception:
            pass

    def _on_quit(self, icon=None, item=None) -> None:
        try:
            self.stop()
            self.app.after(0, self.app.destroy)
        except Exception:
            pass
