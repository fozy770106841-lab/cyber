"""
desktop_ui/app.py — v7 (vault-fix + full theme)
"""

import os
import customtkinter as ctk

from core.app_settings import AppSettings
from core.database import VaultManager
from desktop_ui.components.widgets import GlassCard, NeonButton, Toast
from desktop_ui.i18n import is_rtl, t
from desktop_ui.resource_path import asset_path
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED, apply_global_theme, apply_theme
from desktop_ui.tray import TrayManager
from desktop_ui.views.audit_log_view    import AuditLogView
from desktop_ui.views.cipher_view       import CipherView
from desktop_ui.views.dashboard_view    import DashboardView
from desktop_ui.views.file_crypto_view  import FileCryptoView
from desktop_ui.views.integrity_view    import IntegrityView
from desktop_ui.views.notes_view        import NotesView
from desktop_ui.views.onboarding_view   import show_onboarding_if_needed
from desktop_ui.views.password_gen_view import PasswordGenView
from desktop_ui.views.settings_view     import SettingsView
from desktop_ui.views.shredder_view     import ShredderView
from desktop_ui.views.stego_view        import StegoView
from desktop_ui.views.vault_view        import VaultView

# nav order
NAV_ITEMS = [
    "dashboard", "cipher", "files", "stego", "vault",
    "auditlog", "notes", "passwordgen", "integrity", "shredder", "settings",
]

_NAV_ICONS = {
    "dashboard":   "🏠",
    "cipher":      "🔐",
    "files":       "📦",
    "stego":       "🖼️",
    "vault":       "🗄️",
    "auditlog":    "📜",
    "notes":       "📝",
    "passwordgen": "🎲",
    "integrity":   "✅",
    "shredder":    "🗑️",
    "settings":    "⚙️",
}


class CipherMasterApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        apply_global_theme()

        self.settings = AppSettings()

        # Apply saved theme before building UI
        saved_theme = self.settings.get("theme", "dark")
        apply_theme(saved_theme)

        self.lang = self.settings.get("language", "en")

        self.title("CipherMaster Pro")
        self._set_window_icon()
        self.geometry("1100x680")
        self.minsize(860, 580)
        self.configure(fg_color=COLORS["bg"])

        # col0 = sidebar (fixed), col1 = content (expands)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._current_view_key: str | None = None
        self.views: dict = {}
        self.nav_buttons: dict[str, ctk.CTkButton] = {}

        self._build_sidebar()
        self._build_content()
        self._apply_language()

        self._bind_shortcuts()
        self._show("dashboard")
        self.after(500, self._maybe_show_onboarding)
        self._setup_tray()

    # ──────────────────────────────────────────────────────────────────
    # SIDEBAR
    # ──────────────────────────────────────────────────────────────────
    def _build_sidebar(self) -> None:
        self.sidebar = ctk.CTkFrame(
            self, fg_color=COLORS["surface"],
            corner_radius=0, width=210,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.pack_propagate(False)

        # Brand
        self.brand_label = ctk.CTkLabel(
            self.sidebar,
            font=(FONT_FAMILY, 17, "bold"),
            text_color=COLORS["primary"],
            justify="left",
        )
        self.brand_label.pack(padx=PAD, pady=(PAD + 4, PAD + 4), anchor="w")

        # Divider
        ctk.CTkFrame(self.sidebar, height=1,
                     fg_color=COLORS["secondary"]).pack(
            fill="x", padx=12, pady=(0, 8))

        # Nav buttons
        for key in NAV_ITEMS:
            btn = ctk.CTkButton(
                self.sidebar,
                anchor="w",
                fg_color="transparent",
                hover_color=COLORS["bg"],
                text_color=COLORS["text"],
                corner_radius=RADIUS_MED,
                height=40,
                font=(FONT_FAMILY, 13),
                command=lambda k=key: self._show(k),
            )
            btn.pack(fill="x", padx=8, pady=2)
            self.nav_buttons[key] = btn

        # Version footer
        ctk.CTkLabel(
            self.sidebar, text="v7.0",
            font=(FONT_FAMILY, 10),
            text_color=COLORS["text_dim"],
        ).pack(side="bottom", pady=(0, 8))

    # ──────────────────────────────────────────────────────────────────
    # CONTENT
    # ──────────────────────────────────────────────────────────────────
    def _build_content(self) -> None:
        self.view_container = ctk.CTkFrame(
            self, fg_color=COLORS["bg"],
        )
        self.view_container.grid(row=0, column=1, sticky="nsew")
        self.view_container.grid_columnconfigure(0, weight=1)
        self.view_container.grid_rowconfigure(0, weight=1)

        self._view_factories = {
            "dashboard":   lambda: DashboardView(self.view_container, app=self),
            "cipher":      lambda: CipherView(self.view_container),
            "files":       lambda: FileCryptoView(self.view_container),
            "stego":       lambda: StegoView(self.view_container),
            "vault":       lambda: VaultView(self.view_container),
            "auditlog":    lambda: AuditLogView(self.view_container),
            "notes":       lambda: NotesView(self.view_container),
            "passwordgen": lambda: PasswordGenView(self.view_container),
            "integrity":   lambda: IntegrityView(self.view_container),
            "shredder":    lambda: ShredderView(self.view_container),
            "settings":    lambda: SettingsView(self.view_container, app=self),
        }

    # ──────────────────────────────────────────────────────────────────
    # NAVIGATION  — THE FIX
    # ──────────────────────────────────────────────────────────────────
    def _get_or_build_view(self, key: str):
        if key not in self.views:
            view = self._view_factories[key]()
            # Place ALL views at same grid cell; tkraise() brings one to front
            view.grid(row=0, column=0, sticky="nsew")
            if hasattr(view, "refresh_language"):
                view.refresh_language(self.lang)
            self.views[key] = view
        return self.views[key]

    def _show(self, key: str) -> None:
        if key not in self._view_factories:
            return
        self._current_view_key = key

        # Highlight active nav button
        for k, btn in self.nav_buttons.items():
            btn.configure(
                fg_color=COLORS["secondary"] if k == key else "transparent",
                text_color=COLORS["primary"] if k == key else COLORS["text"],
            )

        # Build view if first visit, then raise it to front
        view = self._get_or_build_view(key)
        view.tkraise()

        # Post-show hooks
        if key == "auditlog" and hasattr(view, "_refresh"):
            view._refresh()
        if key == "dashboard" and hasattr(view, "refresh_stats"):
            self.after(100, view.refresh_stats)

    def switch_tab(self, key: str) -> None:
        self._show(key)

    # ──────────────────────────────────────────────────────────────────
    # THEME SYSTEM — applies to every widget at runtime
    # ──────────────────────────────────────────────────────────────────
    def apply_full_theme(self, theme_name: str) -> None:
        """
        Switch dark ↔ light for ALL live widgets.
        Called from SettingsView theme toggle.
        """
        apply_theme(theme_name)
        self.settings.set("theme", theme_name)

        # Root window + sidebar + content bg
        self.configure(fg_color=COLORS["bg"])
        self.sidebar.configure(fg_color=COLORS["surface"])
        self.view_container.configure(fg_color=COLORS["bg"])
        self.brand_label.configure(text_color=COLORS["primary"])

        # Rebuild nav button colours
        for k, btn in self.nav_buttons.items():
            active = (k == self._current_view_key)
            btn.configure(
                fg_color=COLORS["secondary"] if active else "transparent",
                hover_color=COLORS["bg"],
                text_color=COLORS["primary"] if active else COLORS["text"],
            )

        # Tell every built view to refresh its colours
        for key, view in self.views.items():
            if hasattr(view, "apply_theme"):
                view.apply_theme()

        Toast.show(
            self,
            f"{'☀️ Day' if theme_name == 'light' else '🌙 Night'} mode applied.",
            "success",
        )

    # ──────────────────────────────────────────────────────────────────
    # LANGUAGE
    # ──────────────────────────────────────────────────────────────────
    def _apply_language(self) -> None:
        rtl = is_rtl(self.lang)
        self.brand_label.configure(
            text=t(self.lang, "brand"),
            justify="right" if rtl else "left",
        )
        for key, btn in self.nav_buttons.items():
            icon  = _NAV_ICONS.get(key, "•")
            label = t(self.lang, f"nav.{key}")
            btn.configure(
                text=f"{icon}   {label}",
                anchor="e" if rtl else "w",
            )

        # RTL: swap sidebar to right
        if rtl:
            self.grid_columnconfigure(0, weight=1)
            self.grid_columnconfigure(1, weight=0)
            self.sidebar.grid(row=0, column=1, sticky="nse")
            self.view_container.grid(row=0, column=0, sticky="nsew")
        else:
            self.grid_columnconfigure(0, weight=0)
            self.grid_columnconfigure(1, weight=1)
            self.sidebar.grid(row=0, column=0, sticky="nsw")
            self.view_container.grid(row=0, column=1, sticky="nsew")

        for view in self.views.values():
            if hasattr(view, "refresh_language"):
                view.refresh_language(self.lang)

    def set_language(self, lang: str) -> None:
        self.lang = lang
        self.settings.set("language", lang)
        self._apply_language()

    # ──────────────────────────────────────────────────────────────────
    # SHORTCUTS
    # ──────────────────────────────────────────────────────────────────
    def _bind_shortcuts(self) -> None:
        self.bind_all("<Control-Shift-Delete>",
                      lambda e: self._open_panic_dialog())
        self.bind_all("<Control-l>", lambda e: self._lock_vault())
        self.bind_all("<Control-L>", lambda e: self._lock_vault())
        self.bind_all("<Control-n>", lambda e: self._new_entry())
        self.bind_all("<Control-N>", lambda e: self._new_entry())
        self.bind_all("<Control-f>", lambda e: self._focus_search())
        self.bind_all("<Control-F>", lambda e: self._focus_search())
        for i, key in enumerate(NAV_ITEMS[:9], start=1):
            self.bind_all(f"<Control-Key-{i}>",
                          lambda e, k=key: self._show(k))

    def _lock_vault(self) -> None:
        v = self.views.get("vault")
        if v and hasattr(v, "vault") and v.vault.is_unlocked():
            v.vault.lock()
            v._render()
            Toast.show(self, "🔒 Vault locked", "success")

    def _new_entry(self) -> None:
        from desktop_ui.views import vault_dialogs
        self._show("vault")
        v = self.views.get("vault")
        if v and v.vault.is_unlocked():
            vault_dialogs.open_entry_dialog(v, None)

    def _focus_search(self) -> None:
        self._show("vault")
        v = self.views.get("vault")
        if v and hasattr(v, "search_entry"):
            v.search_entry.focus_set()

    # ──────────────────────────────────────────────────────────────────
    # PANIC DIALOG
    # ──────────────────────────────────────────────────────────────────
    def _open_panic_dialog(self) -> None:
        dialog = ctk.CTkToplevel(self)
        dialog.title("Emergency Panic Wipe")
        dialog.geometry("360x220")
        dialog.configure(fg_color=COLORS["bg"])
        dialog.transient(self)
        dialog.grab_set()
        dialog.attributes("-topmost", True)

        card = GlassCard(dialog, border_color=COLORS["error"])
        card.pack(fill="both", expand=True, padx=12, pady=12)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card, text="🚨 Emergency Panic Wipe",
            font=(FONT_FAMILY, 15, "bold"),
            text_color=COLORS["error"],
        ).grid(row=0, column=0, padx=20, pady=(20, 6))

        ctk.CTkLabel(
            card,
            text="Enter your panic password to destroy the vault.",
            font=(FONT_FAMILY, 11),
            text_color=COLORS["text_dim"],
            justify="center",
        ).grid(row=1, column=0, padx=20, pady=(0, 10))

        pw = ctk.CTkEntry(card, show="*",
                          placeholder_text="Panic password",
                          fg_color=COLORS["bg"],
                          corner_radius=RADIUS_MED)
        pw.grid(row=2, column=0, padx=20, pady=6, sticky="ew")
        pw.focus_set()

        status = ctk.CTkLabel(card, text="",
                              text_color=COLORS["error"],
                              font=(FONT_FAMILY, 11))
        status.grid(row=3, column=0)

        def _attempt():
            vault_manager = VaultManager()
            if vault_manager.check_panic_password(pw.get()):
                vault_manager.panic_wipe()
                os._exit(0)
            status.configure(text="❌ Wrong panic password.")

        pw.bind("<Return>", lambda e: _attempt())
        NeonButton(
            card, text="Execute Wipe", command=_attempt,
            fg_color=COLORS["error"], hover_color="#C53030",
        ).grid(row=4, column=0, padx=20, pady=(4, 20), sticky="ew")

    # ──────────────────────────────────────────────────────────────────
    # ONBOARDING
    # ──────────────────────────────────────────────────────────────────
    def _maybe_show_onboarding(self) -> None:
        show_onboarding_if_needed(
            self, self.settings,
            on_finish=lambda: self._show("vault"),
        )

    # ──────────────────────────────────────────────────────────────────
    # TRAY / WINDOW
    # ──────────────────────────────────────────────────────────────────
    def _set_window_icon(self) -> None:
        try:
            p = asset_path("icons", "app_icon.ico")
            if os.path.exists(p):
                self.iconbitmap(p)
        except Exception:
            pass

    def _setup_tray(self) -> None:
        try:
            self.tray = TrayManager(self)
            self.protocol("WM_DELETE_WINDOW", self._on_close)
            self.bind("<Unmap>", self._on_minimize)
        except Exception:
            self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _on_minimize(self, e) -> None:
        if e.widget is self and self.state() == "iconic":
            self.withdraw()
            self._lock_vault()

    def _on_close(self) -> None:
        self.withdraw()
        self._lock_vault()

    def destroy(self) -> None:
        try:
            if hasattr(self, "tray"):
                self.tray.stop()
        except Exception:
            pass
        super().destroy()


def run_desktop_app() -> None:
    app = CipherMasterApp()
    app.mainloop()
