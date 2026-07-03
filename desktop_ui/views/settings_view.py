"""
desktop_ui/views/settings_view.py — v3
========================================
Settings: Language, Theme (Dark/Light), Auto-Lock, Master Password health.
"""

import customtkinter as ctk

from core.password_gen import calculate_entropy
from desktop_ui.components.widgets import GlassCard, NeonButton
from desktop_ui.i18n import is_rtl, t
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED, current_theme

AUTO_LOCK_OPTIONS = [
    ("1 minute", 60), ("5 minutes", 300), ("15 minutes", 900),
    ("30 minutes", 1800), ("Never", 0),
]

_STRENGTH_COLORS = {
    "Very Weak": "#EF4444", "Weak": "#F97316",
    "Fair": "#EAB308", "Strong": "#22C55E", "Very Strong": "#00FFC2",
}


class SettingsView(ctk.CTkFrame):
    def __init__(self, master, app=None, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(99, weight=1)

        initial_lang = app.lang if app else "en"

        # ── Title ──────────────────────────────────────────────────────
        self.title_label = ctk.CTkLabel(
            self, font=(FONT_FAMILY, 22, "bold"),
            text_color=COLORS["primary"],
        )
        self.title_label.grid(row=0, column=0, sticky="w",
                               padx=PAD, pady=(PAD, 8))

        # ── Language ───────────────────────────────────────────────────
        lang_card = GlassCard(self)
        lang_card.grid(row=1, column=0, sticky="ew",
                        padx=PAD, pady=(0, PAD))
        lang_card.grid_columnconfigure(1, weight=1)

        self.lang_label = ctk.CTkLabel(
            lang_card, text_color=COLORS["text"],
            font=(FONT_FAMILY, 13))
        self.lang_label.grid(row=0, column=0, padx=PAD, pady=PAD, sticky="w")

        self.lang_switch = ctk.CTkSegmentedButton(
            lang_card, values=["English", "العربية"],
            command=self._on_lang_switch,
            fg_color=COLORS["bg"],
            selected_color=COLORS["primary"],
            selected_hover_color="#00D9A8",
            text_color="#0B0F19",
        )
        self.lang_switch.set("العربية" if initial_lang == "ar" else "English")
        self.lang_switch.grid(row=0, column=1, padx=PAD, pady=PAD, sticky="e")

        # ── Theme ──────────────────────────────────────────────────────
        theme_card = GlassCard(self)
        theme_card.grid(row=2, column=0, sticky="ew",
                         padx=PAD, pady=(0, PAD))
        theme_card.grid_columnconfigure(1, weight=1)

        self.theme_title = ctk.CTkLabel(
            theme_card, text="🎨  Appearance Theme",
            font=(FONT_FAMILY, 13, "bold"),
            text_color=COLORS["text"],
        )
        self.theme_title.grid(row=0, column=0, padx=PAD, pady=(PAD, 4), sticky="w")

        ctk.CTkLabel(
            theme_card,
            text="Switch between the dark Cyber theme and the bright Day theme.",
            font=(FONT_FAMILY, 11), text_color=COLORS["text_dim"],
        ).grid(row=1, column=0, columnspan=2, padx=PAD, pady=(0, 8), sticky="w")

        # Theme toggle buttons
        btn_row = ctk.CTkFrame(theme_card, fg_color="transparent")
        btn_row.grid(row=2, column=0, columnspan=2,
                     padx=PAD, pady=(0, PAD), sticky="w")

        self._dark_btn = ctk.CTkButton(
            btn_row,
            text="🌙  Night Mode",
            width=140, height=38,
            fg_color=COLORS["secondary"],
            hover_color="#6D28D9",
            text_color="#FFFFFF",
            corner_radius=RADIUS_MED,
            font=(FONT_FAMILY, 13, "bold"),
            command=lambda: self._set_theme("dark"),
        )
        self._dark_btn.pack(side="left", padx=(0, 10))

        self._light_btn = ctk.CTkButton(
            btn_row,
            text="☀️  Day Mode",
            width=140, height=38,
            fg_color="#E2E8F0",
            hover_color="#CBD5E0",
            text_color="#1A202C",
            corner_radius=RADIUS_MED,
            font=(FONT_FAMILY, 13, "bold"),
            command=lambda: self._set_theme("light"),
        )
        self._light_btn.pack(side="left")

        # Active indicator
        self._theme_status = ctk.CTkLabel(
            theme_card, text="",
            font=(FONT_FAMILY, 11), text_color=COLORS["primary"],
        )
        self._theme_status.grid(row=3, column=0, columnspan=2,
                                 padx=PAD, pady=(0, PAD), sticky="w")

        self._update_theme_buttons()

        # ── Auto-Lock ──────────────────────────────────────────────────
        lock_card = GlassCard(self)
        lock_card.grid(row=3, column=0, sticky="ew",
                        padx=PAD, pady=(0, PAD))
        lock_card.grid_columnconfigure(1, weight=1)

        self.autolock_label = ctk.CTkLabel(
            lock_card, text_color=COLORS["text"],
            font=(FONT_FAMILY, 13))
        self.autolock_label.grid(row=0, column=0, padx=PAD, pady=PAD, sticky="w")

        current_seconds = app.settings.get("auto_lock_seconds", 300) if app else 300
        current_display = next(
            (lbl for lbl, secs in AUTO_LOCK_OPTIONS if secs == current_seconds),
            "5 minutes",
        )
        self.autolock_menu = ctk.CTkOptionMenu(
            lock_card,
            values=[lbl for lbl, _ in AUTO_LOCK_OPTIONS],
            command=self._on_autolock_change,
            fg_color=COLORS["bg"],
            button_color=COLORS["secondary"],
            button_hover_color="#6D28D9",
            corner_radius=RADIUS_MED,
        )
        self.autolock_menu.set(current_display)
        self.autolock_menu.grid(row=0, column=1, padx=PAD, pady=PAD, sticky="e")

        ctk.CTkLabel(
            lock_card,
            text="How long the Vault stays unlocked while idle.",
            text_color=COLORS["text_dim"],
            font=(FONT_FAMILY, 11),
        ).grid(row=1, column=0, columnspan=2, padx=PAD, pady=(0, PAD), sticky="w")

        # ── Master Password Health ──────────────────────────────────────
        mp_card = GlassCard(self)
        mp_card.grid(row=4, column=0, sticky="ew",
                      padx=PAD, pady=(0, PAD))
        mp_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            mp_card, text="🔑  Master Password Health",
            font=(FONT_FAMILY, 13, "bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, padx=PAD, pady=(PAD, 4), sticky="w")

        ctk.CTkLabel(
            mp_card,
            text="Test your master password strength without storing it anywhere.",
            font=(FONT_FAMILY, 11), text_color=COLORS["text_dim"],
        ).grid(row=1, column=0, padx=PAD, pady=(0, 6), sticky="w")

        self._mp_entry = ctk.CTkEntry(
            mp_card, show="*",
            placeholder_text="Type master password to check…",
            fg_color=COLORS["bg"], corner_radius=RADIUS_MED,
        )
        self._mp_entry.grid(row=2, column=0, padx=PAD, sticky="ew")
        self._mp_entry.bind("<KeyRelease>", self._on_mp_type)

        self._mp_bar = ctk.CTkProgressBar(
            mp_card, height=8, corner_radius=4,
            progress_color=COLORS["text_dim"],
            fg_color=COLORS["bg"],
        )
        self._mp_bar.set(0)
        self._mp_bar.grid(row=3, column=0, padx=PAD, pady=(6, 4), sticky="ew")

        self._mp_lbl = ctk.CTkLabel(
            mp_card, text="",
            font=(FONT_FAMILY, 11), text_color=COLORS["text_dim"],
        )
        self._mp_lbl.grid(row=4, column=0, padx=PAD,
                           pady=(0, PAD), sticky="w")

        # ── Shortcuts reference ────────────────────────────────────────
        kb_card = GlassCard(self)
        kb_card.grid(row=5, column=0, sticky="ew",
                      padx=PAD, pady=(0, PAD))
        kb_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            kb_card, text="⌨️  Keyboard Shortcuts",
            font=(FONT_FAMILY, 13, "bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, padx=PAD, pady=(PAD, 6), sticky="w")

        shortcuts = [
            ("Ctrl+L",           "Lock vault instantly"),
            ("Ctrl+N",           "New vault entry"),
            ("Ctrl+F",           "Focus vault search"),
            ("Ctrl+1 … 9",       "Jump to tab"),
            ("Ctrl+Shift+Del",   "Emergency panic wipe"),
        ]
        for i, (key, desc) in enumerate(shortcuts):
            row_f = ctk.CTkFrame(kb_card, fg_color="transparent")
            row_f.grid(row=i+1, column=0, sticky="ew",
                       padx=PAD, pady=1)
            row_f.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(row_f, text=key,
                         font=(FONT_FAMILY, 11, "bold"),
                         text_color=COLORS["primary"],
                         width=120, anchor="w").grid(
                row=0, column=0, sticky="w")
            ctk.CTkLabel(row_f, text=desc,
                         font=(FONT_FAMILY, 11),
                         text_color=COLORS["text_dim"],
                         anchor="w").grid(row=0, column=1, sticky="w")

        ctk.CTkFrame(kb_card, fg_color="transparent", height=PAD).grid(
            row=len(shortcuts)+1, column=0)

        self.refresh_language(initial_lang)

    # ──────────────────────────────────────────────────────────────────
    # THEME
    # ──────────────────────────────────────────────────────────────────
    def _set_theme(self, name: str) -> None:
        if self.app:
            self.app.apply_full_theme(name)
        self._update_theme_buttons()

    def _update_theme_buttons(self) -> None:
        active = current_theme()
        try:
            self._dark_btn.configure(
                border_width=2 if active == "dark" else 0,
                border_color=COLORS["primary"],
            )
            self._light_btn.configure(
                border_width=2 if active == "light" else 0,
                border_color=COLORS["primary"],
            )
            self._theme_status.configure(
                text=f"Active: {'🌙 Night Mode' if active == 'dark' else '☀️ Day Mode'}"
            )
        except Exception:
            pass

    def apply_theme(self) -> None:
        """Called by app.apply_full_theme to refresh this view's colours."""
        self._update_theme_buttons()

    # ──────────────────────────────────────────────────────────────────
    # MASTER PASSWORD HEALTH
    # ──────────────────────────────────────────────────────────────────
    def _on_mp_type(self, _=None) -> None:
        pw = self._mp_entry.get()
        if not pw:
            self._mp_bar.set(0)
            self._mp_lbl.configure(text="")
            return
        res   = calculate_entropy(pw)
        color = _STRENGTH_COLORS.get(res["strength"], COLORS["text_dim"])
        self._mp_bar.configure(progress_color=color)
        self._mp_bar.set(min(res["bits"] / 128, 1.0))
        self._mp_lbl.configure(
            text=f"{res['strength']}  ·  {res['bits']} bits of entropy",
            text_color=color,
        )

    # ──────────────────────────────────────────────────────────────────
    # CALLBACKS
    # ──────────────────────────────────────────────────────────────────
    def _on_lang_switch(self, value: str) -> None:
        if self.app:
            self.app.set_language("ar" if value == "العربية" else "en")

    def _on_autolock_change(self, value: str) -> None:
        seconds = next(
            (s for lbl, s in AUTO_LOCK_OPTIONS if lbl == value), 300)
        if self.app:
            self.app.settings.set("auto_lock_seconds", seconds)
            v = self.app.views.get("vault")
            if v:
                v.AUTO_LOCK_SECONDS = seconds if seconds > 0 else float("inf")

    # ──────────────────────────────────────────────────────────────────
    # LANGUAGE
    # ──────────────────────────────────────────────────────────────────
    def refresh_language(self, lang: str) -> None:
        anchor = "e" if is_rtl(lang) else "w"
        self.title_label.configure(
            text=t(lang, "settings.title"), anchor=anchor)
        self.lang_label.configure(text=t(lang, "settings.language"))
        self.autolock_label.configure(
            text="Auto-Lock After" if lang == "en" else "القفل التلقائي بعد")
