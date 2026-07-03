"""
desktop_ui/components/widgets.py
=================================
Reusable styled building blocks. Every view in desktop_ui/views/ builds
itself out of these instead of raw CTk widgets, so the Cyber-Dark look
(glassmorphic cards, neon accents, rounded corners >= 20px) stays
consistent everywhere without copy-pasting style kwargs into every view.
"""

import customtkinter as ctk

from desktop_ui.theme import COLORS, FONT_FAMILY, RADIUS_LARGE, RADIUS_MED


# ──────────────────────────────────────────────────────────────────────────
# UTILITY HELPERS — shared by views that need common non-widget logic
# ──────────────────────────────────────────────────────────────────────────

def human_size(num_bytes: int) -> str:
    """Convert a byte count to a human-readable string (e.g. 1.4 MB)."""
    size = float(num_bytes)
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def human_size(num_bytes: int) -> str:
    """Formats a byte count as a human-readable size string (e.g. '4.2 MB').
    Shared by any view that lists workspace files (file_crypto_view, stego_view)
    so the formatting logic exists in exactly one place."""
    size = float(num_bytes)
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


class GlassCard(ctk.CTkFrame):
    """A frosted-glass-style card: dark slate surface, large radius, subtle purple border."""

    def __init__(self, master, **kwargs):
        kwargs.setdefault("fg_color", COLORS["surface"])
        kwargs.setdefault("corner_radius", RADIUS_LARGE)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", COLORS["secondary"])
        super().__init__(master, **kwargs)


class NeonButton(ctk.CTkButton):
    """Primary action button — neon cyan accent, used for 'Run', 'Save', 'Encrypt', etc."""

    def __init__(self, master, **kwargs):
        kwargs.setdefault("fg_color", COLORS["primary"])
        kwargs.setdefault("text_color", "#04110C")
        kwargs.setdefault("hover_color", "#00D9A8")
        kwargs.setdefault("corner_radius", RADIUS_MED)
        kwargs.setdefault("font", (FONT_FAMILY, 14, "bold"))
        super().__init__(master, **kwargs)


class DangerButton(ctk.CTkButton):
    """Destructive-action button — crimson red, reserved for Panic Mode / Shredder / Delete."""

    def __init__(self, master, **kwargs):
        kwargs.setdefault("fg_color", COLORS["error"])
        kwargs.setdefault("text_color", "#FFFFFF")
        kwargs.setdefault("hover_color", "#C53030")
        kwargs.setdefault("corner_radius", RADIUS_MED)
        kwargs.setdefault("font", (FONT_FAMILY, 14, "bold"))
        super().__init__(master, **kwargs)


class Toast(ctk.CTkToplevel):
    """
    A transient, borderless notification in the bottom-right corner of the
    parent window that self-destructs after `duration_ms`. Don't instantiate
    directly — use Toast.show(parent, message, kind).
    """

    def __init__(self, parent, message: str, kind: str = "success", duration_ms: int = 2600):
        super().__init__(parent)
        self.overrideredirect(True)   # no OS title bar/border
        self.attributes("-topmost", True)
        try:
            self.configure(fg_color=COLORS["bg"])
        except Exception:
            pass  # some platforms reject transparent/overridden toplevels — fail silently

        accent = COLORS["primary"] if kind == "success" else COLORS["error"]
        frame = ctk.CTkFrame(
            self, fg_color=COLORS["surface"], corner_radius=RADIUS_MED,
            border_width=2, border_color=accent,
        )
        frame.pack(padx=2, pady=2)
        ctk.CTkLabel(
            frame, text=message, text_color=accent,
            font=(FONT_FAMILY, 13, "bold"),
        ).pack(padx=18, pady=12)

        self._position_near(parent)
        self.after(duration_ms, self._safe_destroy)

    def _position_near(self, parent) -> None:
        try:
            self.update_idletasks()
            px, py = parent.winfo_rootx(), parent.winfo_rooty()
            pw, ph = parent.winfo_width(), parent.winfo_height()
            w, h = self.winfo_width(), self.winfo_height()
            x = px + pw - w - 28
            y = py + ph - h - 28
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass  # worst case the toast appears at the OS default position

    def _safe_destroy(self) -> None:
        try:
            self.destroy()
        except Exception:
            pass  # window may already be gone if the app is closing

    @staticmethod
    def show(parent, message: str, kind: str = "success") -> None:
        try:
            Toast(parent, message, kind)
        except Exception:
            pass  # a failed toast must never crash the app — it's just a notification


# ──────────────────────────────────────────────────────────────────────────
# SHARE WIDGET
# ──────────────────────────────────────────────────────────────────────────

import os
import subprocess
import sys
import urllib.parse


class ShareWidget(ctk.CTkFrame):
    """
    A reusable share bar that appears after any successful operation.

    Modes:
        text  — share a text string (cipher output, password, note body…)
                via WhatsApp Web, Telegram Web, Email, or copy to clipboard.
        file  — share a file (encrypted/decrypted/stego output…) via the
                OS native share sheet (where available) or the file manager.

    Usage:
        # Text mode (e.g. after cipher encrypt):
        share = ShareWidget(parent, mode="text")
        share.pack(fill="x", padx=PAD, pady=(0, PAD))
        share.set_text("Hello world")

        # File mode (e.g. after file encryption):
        share = ShareWidget(parent, mode="file")
        share.pack(fill="x", padx=PAD, pady=(0, PAD))
        share.set_file("/path/to/output.cmpf")

    Call share.hide() / share.show() to control visibility.
    The widget starts hidden; it reveals itself automatically when
    set_text() / set_file() is called with a non-empty value.
    """

    _WHATSAPP_COLOR  = "#25D366"
    _TELEGRAM_COLOR  = "#2AABEE"
    _EMAIL_COLOR     = "#EA4335"
    _COPY_COLOR      = "#7C3AED"
    _OPEN_COLOR      = "#0EA5E9"

    def __init__(self, master, mode: str = "text", **kwargs):
        """
        Args:
            master: parent widget
            mode:   "text" or "file"
        """
        assert mode in ("text", "file"), "mode must be 'text' or 'file'"
        kwargs.setdefault("fg_color", COLORS["surface"])
        kwargs.setdefault("corner_radius", RADIUS_LARGE)
        super().__init__(master, **kwargs)

        self._mode     = mode
        self._text     = ""
        self._filepath = ""
        self._packed   = False   # track whether grid/pack has been called

        self._build()
        self._set_state(active=False)

    # ------------------------------------------------------------------
    # INTERNAL BUILD
    # ------------------------------------------------------------------
    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)

        header_row = ctk.CTkFrame(self, fg_color="transparent")
        header_row.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 4))

        ctk.CTkLabel(
            header_row,
            text="📤 Share",
            font=(FONT_FAMILY, 12, "bold"),
            text_color=COLORS["text_dim"],
        ).pack(side="left")

        self._status = ctk.CTkLabel(
            header_row, text="", font=(FONT_FAMILY, 11),
            text_color=COLORS["primary"],
        )
        self._status.pack(side="left", padx=(10, 0))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 10))

        if self._mode == "text":
            self._btn_whatsapp = self._mk_btn(
                btn_row, "WhatsApp", self._WHATSAPP_COLOR, self._share_whatsapp)
            self._btn_telegram = self._mk_btn(
                btn_row, "Telegram", self._TELEGRAM_COLOR, self._share_telegram)
            self._btn_email    = self._mk_btn(
                btn_row, "Email",    self._EMAIL_COLOR,    self._share_email)
            self._btn_copy     = self._mk_btn(
                btn_row, "📋 Copy", self._COPY_COLOR,      self._copy_to_clipboard)
        else:
            self._btn_open   = self._mk_btn(
                btn_row, "📂 Open Folder",  self._OPEN_COLOR,    self._reveal_in_explorer)
            self._btn_whatsapp = self._mk_btn(
                btn_row, "WhatsApp Doc", self._WHATSAPP_COLOR, self._share_file_whatsapp)
            self._btn_email  = self._mk_btn(
                btn_row, "📧 Email File", self._EMAIL_COLOR,    self._share_file_email)
            self._btn_copy   = self._mk_btn(
                btn_row, "📋 Copy Path", self._COPY_COLOR,      self._copy_path)

    @staticmethod
    def _mk_btn(parent, label: str, color: str, cmd) -> ctk.CTkButton:
        btn = ctk.CTkButton(
            parent, text=label, command=cmd,
            fg_color=color, hover_color=color,
            text_color="#FFFFFF", corner_radius=RADIUS_MED,
            font=(FONT_FAMILY, 12, "bold"),
            width=0,
        )
        btn.pack(side="left", padx=4, pady=0)
        return btn

    # ------------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------------
    def set_text(self, text: str) -> None:
        """Update the shared text and reveal the widget."""
        self._text = text
        preview = text[:40].replace("\n", " ") + ("…" if len(text) > 40 else "")
        self._status.configure(text=f'"{preview}"')
        self._set_state(active=bool(text))

    def set_file(self, filepath: str) -> None:
        """Update the shared file path and reveal the widget."""
        self._filepath = filepath
        name = os.path.basename(filepath) if filepath else ""
        self._status.configure(text=name)
        self._set_state(active=bool(filepath and os.path.exists(filepath)))

    def clear(self) -> None:
        """Hide the widget and clear stored data."""
        self._text = ""
        self._filepath = ""
        self._status.configure(text="")
        self._set_state(active=False)

    def show(self) -> None:
        self.grid()

    def hide(self) -> None:
        self.grid_remove()

    # ------------------------------------------------------------------
    # ACTIVE / INACTIVE STATE
    # ------------------------------------------------------------------
    def _set_state(self, active: bool) -> None:
        if active:
            self.grid()
        else:
            self.grid_remove()

    # ------------------------------------------------------------------
    # TEXT SHARE ACTIONS
    # ------------------------------------------------------------------
    def _share_whatsapp(self) -> None:
        encoded = urllib.parse.quote(self._text)
        url = f"https://wa.me/?text={encoded}"
        self._open_url(url)

    def _share_telegram(self) -> None:
        encoded = urllib.parse.quote(self._text)
        url = f"https://t.me/share/url?url=&text={encoded}"
        self._open_url(url)

    def _share_email(self) -> None:
        subject = urllib.parse.quote("Shared from CipherMaster Pro")
        body    = urllib.parse.quote(self._text)
        self._open_url(f"mailto:?subject={subject}&body={body}")

    def _copy_to_clipboard(self) -> None:
        try:
            self.clipboard_clear()
            self.clipboard_append(self._text)
            Toast.show(self.winfo_toplevel(), "📋 Copied to clipboard", "success")
        except Exception as e:
            Toast.show(self.winfo_toplevel(), f"❌ Copy failed: {e}", "error")

    # ------------------------------------------------------------------
    # FILE SHARE ACTIONS
    # ------------------------------------------------------------------
    def _reveal_in_explorer(self) -> None:
        """Open the folder containing the file in the OS file manager."""
        folder = os.path.dirname(self._filepath)
        try:
            if sys.platform == "win32":
                # highlight the specific file in Explorer
                subprocess.Popen(["explorer", "/select,", self._filepath])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", self._filepath])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as e:
            Toast.show(self.winfo_toplevel(), f"❌ {e}", "error")

    def _share_file_whatsapp(self) -> None:
        """
        WhatsApp Web doesn't support direct file upload via a URL scheme,
        so we open WhatsApp Web and show a tip toast — the user can drag
        the file from the now-open folder.
        """
        self._reveal_in_explorer()
        self._open_url("https://web.whatsapp.com")
        Toast.show(
            self.winfo_toplevel(),
            "📂 Folder opened + WhatsApp Web launched.\nDrag the file into the chat.",
            "success",
        )

    def _share_file_email(self) -> None:
        subject = urllib.parse.quote("Encrypted file from CipherMaster Pro")
        body    = urllib.parse.quote(
            f"Please find the attached file: {os.path.basename(self._filepath)}\n\n"
            "Sent via CipherMaster Pro."
        )
        self._open_url(f"mailto:?subject={subject}&body={body}")
        self._reveal_in_explorer()

    def _copy_path(self) -> None:
        try:
            self.clipboard_clear()
            self.clipboard_append(self._filepath)
            Toast.show(self.winfo_toplevel(), "📋 Path copied", "success")
        except Exception as e:
            Toast.show(self.winfo_toplevel(), f"❌ {e}", "error")

    # ------------------------------------------------------------------
    # HELPERS
    # ------------------------------------------------------------------
    @staticmethod
    def _open_url(url: str) -> None:
        import webbrowser
        webbrowser.open(url)
