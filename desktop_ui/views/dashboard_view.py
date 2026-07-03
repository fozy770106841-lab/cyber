"""
desktop_ui/views/dashboard_view.py — v3
=========================================
Professional dashboard with:
  • Security Score bar (animated)
  • 6 animated stat cards (count-up + border glow)
  • Security Alerts panel
  • Scrollable Quick Actions
  • Rotating tips
  • Day/Night theme toggle
"""

import threading
import customtkinter as ctk

from desktop_ui.components.widgets import GlassCard, NeonButton, Toast
from desktop_ui.i18n import is_rtl, t
from desktop_ui.theme import COLORS as _C, FONT_FAMILY, PAD, RADIUS_MED, RADIUS_LARGE

_STAT_META = [
    ("total",      "🔑", "Total Entries",   "#00FFC2"),
    ("weak",       "⚠️",  "Weak Passwords",  "#EF4444"),
    ("duplicates", "🔁", "Duplicates",      "#F97316"),
    ("favorites",  "⭐", "Favourites",      "#FBBF24"),
    ("categories", "🏷️", "Categories",      "#60A5FA"),
    ("trash",      "🗑️", "In Trash",        "#94A3B8"),
]

_QUICK_ACTIONS = [
    ("🔐", "Open Vault",        "vault"),
    ("🎲", "Generate Password", "passwordgen"),
    ("🔤", "Cipher Workbench",  "cipher"),
    ("📁", "Encrypt a File",    "files"),
    ("📝", "Encrypted Notes",   "notes"),
    ("🖼️", "Steganography",     "stego"),
    ("🗑️", "Secure Shredder",   "shredder"),
    ("🛡️", "Integrity Checker", "integrity"),
    ("📋", "Audit Log",         "auditlog"),
    ("⚙️", "Settings",          "settings"),
]

_TIPS = [
    "💡  Ctrl+Space → search vault, notes and tabs instantly.",
    "💡  Enable TOTP on critical vault entries for 2-factor protection.",
    "💡  After encrypting files, shred the originals with Secure Shredder.",
    "💡  Run Breach Check regularly — passwords never leave your device.",
    "💡  Passphrases (4+ words) are easier to remember and harder to crack.",
    "💡  Auto-Lock is your safety net — set it to 5 minutes or less.",
    "💡  Steganography hides files inside images for deniable storage.",
    "💡  Export an encrypted vault backup before making major changes.",
]


def _lerp(c1: str, c2: str, t: float) -> str:
    try:
        r1,g1,b1 = int(c1[1:3],16),int(c1[3:5],16),int(c1[5:7],16)
        r2,g2,b2 = int(c2[1:3],16),int(c2[3:5],16),int(c2[5:7],16)
        r=int(r1+(r2-r1)*t); g=int(g1+(g2-g1)*t); b=int(b1+(b2-b1)*t)
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return c2


# ── Stat Card ─────────────────────────────────────────────────────────────

class _StatCard(ctk.CTkFrame):
    def __init__(self, master, icon, label, color, on_click=None, **kw):
        kw.setdefault("fg_color",      _C["surface"])
        kw.setdefault("corner_radius", RADIUS_LARGE)
        kw.setdefault("border_width",  1)
        kw.setdefault("border_color",  _C["secondary"])
        super().__init__(master, **kw)
        self._color    = color
        self._target   = 0
        self._cur      = 0
        self._glow_t   = 0.0
        self._anim_job = None
        self._glow_job = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(self, text=icon, font=(FONT_FAMILY, 22),
                     text_color=_C["text"]).grid(row=0, column=0, pady=(16, 0))

        self._num = ctk.CTkLabel(self, text="—",
                                  font=(FONT_FAMILY, 30, "bold"),
                                  text_color=color)
        self._num.grid(row=1, column=0, pady=2)

        ctk.CTkLabel(self, text=label, font=(FONT_FAMILY, 10),
                     text_color=_C["text_dim"],
                     wraplength=110, justify="center").grid(row=2, column=0, pady=(0, 14))

        if on_click:
            overlay = ctk.CTkButton(self, text="", fg_color="transparent",
                                    hover_color=_C["surface"],
                                    command=on_click, corner_radius=RADIUS_LARGE)
            overlay.place(relx=0, rely=0, relwidth=1, relheight=1)

        self.bind("<Enter>", lambda _: self._glow(True))
        self.bind("<Leave>", lambda _: self._glow(False))

    def set_value(self, v: int):
        if self._anim_job:
            try: self.after_cancel(self._anim_job)
            except: pass
        self._target = max(0, int(v))
        self._cur    = 0
        self._tick()

    def _tick(self):
        diff = self._target - self._cur
        if diff <= 0:
            try: self._num.configure(text=str(self._target))
            except: pass
            return
        self._cur += max(1, diff // 6)
        self._cur  = min(self._cur, self._target)
        try:
            self._num.configure(text=str(self._cur))
        except: return
        if self._cur < self._target:
            self._anim_job = self.after(28, self._tick)

    def _glow(self, fwd: bool):
        if self._glow_job:
            try: self.after_cancel(self._glow_job)
            except: pass
        step = 0.14 if fwd else -0.14
        def _f():
            self._glow_t = max(0.0, min(1.0, self._glow_t + step))
            col = _lerp(_C["secondary"], self._color, self._glow_t)
            try: self.configure(border_color=col)
            except: return
            if (fwd and self._glow_t < 1.0) or (not fwd and self._glow_t > 0.0):
                self._glow_job = self.after(12, _f)
        _f()


# ── Dashboard View ────────────────────────────────────────────────────────

class DashboardView(ctk.CTkFrame):

    def __init__(self, master, app=None, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app          = app
        self._stat_cards: dict[str, _StatCard] = {}
        self._tip_idx     = 0
        self._tip_lbl     = None
        self._alert_frame = None
        self._score_num   = None
        self._score_bar   = None
        self._grade_lbl   = None
        self._score_hint  = None

        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(3, weight=1)

        self._build_header()
        self._build_score()
        self._build_stat_cards()
        self._build_bottom()

        self.after(5000, self._rotate_tip)

    # ── HEADER ──────────────────────────────────────────────────────────

    def _build_header(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, columnspan=2, sticky="ew", padx=PAD, pady=(PAD, 2))
        hdr.grid_columnconfigure(1, weight=1)

        self.title_label = ctk.CTkLabel(
            hdr, text="🏠  Dashboard",
            font=(FONT_FAMILY, 22, "bold"), text_color=_C["primary"])
        self.title_label.grid(row=0, column=0, sticky="w")

        self.subtitle_label = ctk.CTkLabel(
            hdr, text="Your security at a glance",
            font=(FONT_FAMILY, 11), text_color=_C["text_dim"])
        self.subtitle_label.grid(row=1, column=0, sticky="w")

        # Right side: theme toggle + refresh
        btn_frame = ctk.CTkFrame(hdr, fg_color="transparent")
        btn_frame.grid(row=0, column=2, rowspan=2, sticky="e")

        self._theme_btn = ctk.CTkButton(
            btn_frame, text="☀️  Day Mode", width=110, height=30,
            fg_color=_C["surface"], hover_color="#334155",
            text_color=_C["text_dim"], font=(FONT_FAMILY, 11),
            corner_radius=RADIUS_MED, command=self._toggle_theme,
        )
        self._theme_btn.pack(side="left", padx=(0, 8))

        NeonButton(
            btn_frame, text="⟳  Refresh", width=100, height=30,
            fg_color=_C["surface"], hover_color="#334155",
            text_color=_C["text_dim"], font=(FONT_FAMILY, 11),
            command=self.refresh_stats,
        ).pack(side="left")

    # ── THEME TOGGLE ────────────────────────────────────────────────────

    def _toggle_theme(self):
        from desktop_ui.theme import apply_theme, current_theme
        new = "light" if current_theme() == "dark" else "dark"
        apply_theme(new)
        label = "🌙  Night Mode" if new == "light" else "☀️  Day Mode"
        try:
            self._theme_btn.configure(text=label)
        except Exception:
            pass
        Toast.show(
            self.winfo_toplevel(),
            f"{'🌙 Night' if new == 'dark' else '☀️ Day'} mode — restart for full effect.",
            "success",
        )
        # Save preference
        if self.app and hasattr(self.app, "settings"):
            self.app.settings.set("theme", new)

    # ── SECURITY SCORE ───────────────────────────────────────────────────

    def _build_score(self):
        card = GlassCard(self)
        card.grid(row=1, column=0, columnspan=2,
                  sticky="ew", padx=PAD, pady=(4, 4))
        card.grid_columnconfigure(1, weight=1)
        card.grid_columnconfigure(2, weight=0)

        # Big number
        self._score_num = ctk.CTkLabel(
            card, text="—", width=72,
            font=(FONT_FAMILY, 36, "bold"), text_color=_C["primary"])
        self._score_num.grid(row=0, column=0, rowspan=3,
                             padx=(20, 10), pady=14, sticky="nsew")

        # Label + bar + grade
        ctk.CTkLabel(card, text="Security Score",
                     font=(FONT_FAMILY, 11, "bold"),
                     text_color=_C["text_dim"]).grid(
            row=0, column=1, sticky="sw", pady=(14, 0))

        self._score_bar = ctk.CTkProgressBar(
            card, height=12, corner_radius=6,
            progress_color=_C["primary"], fg_color="#1E293B")
        self._score_bar.set(0)
        self._score_bar.grid(row=1, column=1, sticky="ew",
                             padx=(0, 20), pady=(4, 0))

        self._grade_lbl = ctk.CTkLabel(
            card, text="",
            font=(FONT_FAMILY, 11), text_color=_C["text_dim"])
        self._grade_lbl.grid(row=2, column=1, sticky="w", pady=(2, 14))

        # Hint (right side)
        self._score_hint = ctk.CTkLabel(
            card,
            text="Unlock the Vault to\ncalculate your score",
            font=(FONT_FAMILY, 10), text_color=_C["text_dim"],
            justify="right")
        self._score_hint.grid(row=0, column=2, rowspan=3,
                              padx=(0, 20), pady=14, sticky="e")

    def _apply_score(self, data: dict):
        score = data.get("score", 0)
        grade = data.get("grade", "—")
        bd    = data.get("breakdown", {})
        color = {"Excellent": "#00FFC2", "Good": "#22C55E",
                 "Fair": "#EAB308", "Poor": "#F97316",
                 "Critical": "#EF4444"}.get(grade, _C["text_dim"])
        try:
            self._score_num.configure(text=str(score), text_color=color)
            self._score_bar.configure(progress_color=color)
            self._score_bar.set(score / 100)
            self._grade_lbl.configure(text=grade, text_color=color)
            parts = []
            if bd.get("weak_penalty"): parts.append(f"-{bd['weak_penalty']} weak")
            if bd.get("dup_penalty"):  parts.append(f"-{bd['dup_penalty']} dupes")
            hint = "  ·  ".join(parts) if parts else "No deductions ✓"
            self._score_hint.configure(text=hint, text_color=color)
        except Exception:
            pass

    # ── STAT CARDS ───────────────────────────────────────────────────────

    def _build_stat_cards(self):
        outer = ctk.CTkFrame(self, fg_color="transparent")
        outer.grid(row=2, column=0, columnspan=2,
                   sticky="ew", padx=PAD, pady=(4, 4))
        outer.grid_columnconfigure((0, 1, 2), weight=1)

        for idx, (key, icon, label, color) in enumerate(_STAT_META):
            card = _StatCard(
                outer, icon=icon, label=label, color=color,
                on_click=lambda: self.app.switch_tab("vault") if self.app else None,
                height=128,
            )
            card.grid(row=idx // 3, column=idx % 3,
                      padx=5, pady=5, sticky="nsew")
            self._stat_cards[key] = card

    # ── BOTTOM: Alerts (left) + Quick Actions (right) ────────────────────

    def _build_bottom(self):
        # ── Security Alerts ──────────────────────────────────────────
        alerts_card = GlassCard(self)
        alerts_card.grid(row=3, column=0, sticky="nsew",
                         padx=(PAD, 5), pady=(0, PAD))
        alerts_card.grid_columnconfigure(0, weight=1)
        alerts_card.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(alerts_card, text="🚨  Security Alerts",
                     font=(FONT_FAMILY, 13, "bold"),
                     text_color=_C["text"]).grid(
            row=0, column=0, sticky="w", padx=14, pady=(12, 4))

        self._alert_frame = ctk.CTkScrollableFrame(
            alerts_card, fg_color="transparent",
            label_text="", height=150)
        self._alert_frame.grid(row=1, column=0, sticky="nsew",
                               padx=6, pady=(0, 8))
        self._alert_frame.grid_columnconfigure(0, weight=1)
        self._show_alert_placeholder()

        # ── Tips ─────────────────────────────────────────────────────
        tip_card = GlassCard(self)
        tip_card.grid(row=4, column=0, sticky="ew",
                      padx=(PAD, 5), pady=(0, PAD))
        tip_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(tip_card, text="💡  Tip",
                     font=(FONT_FAMILY, 11, "bold"),
                     text_color=_C["text_dim"]).grid(
            row=0, column=0, sticky="w", padx=14, pady=(10, 2))

        self._tip_lbl = ctk.CTkLabel(
            tip_card, text=_TIPS[0],
            font=(FONT_FAMILY, 11), text_color=_C["text_dim"],
            wraplength=340, justify="left")
        self._tip_lbl.grid(row=1, column=0, sticky="ew",
                           padx=14, pady=(0, 12))

        # ── Quick Actions (scrollable) ────────────────────────────────
        qa_card = GlassCard(self)
        qa_card.grid(row=3, column=1, rowspan=2, sticky="nsew",
                     padx=(5, PAD), pady=(0, PAD))
        qa_card.grid_columnconfigure(0, weight=1)
        qa_card.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(qa_card, text="⚡  Quick Actions",
                     font=(FONT_FAMILY, 13, "bold"),
                     text_color=_C["text"]).grid(
            row=0, column=0, sticky="w", padx=14, pady=(12, 6))

        scroll = ctk.CTkScrollableFrame(
            qa_card, fg_color="transparent",
            label_text="",
            scrollbar_button_color=_C["secondary"],
            scrollbar_button_hover_color=_C["primary"],
        )
        scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 8))
        scroll.grid_columnconfigure(0, weight=1)

        for icon, label, tab in _QUICK_ACTIONS:
            def _cmd(t=tab):
                if self.app: self.app.switch_tab(t)

            btn = ctk.CTkButton(
                scroll,
                text=f"{icon}    {label}",
                anchor="w",
                fg_color=_C["bg"],
                hover_color=_C["surface"],
                text_color=_C["text"],
                font=(FONT_FAMILY, 12),
                corner_radius=RADIUS_MED,
                height=38,
                command=_cmd,
            )
            btn.pack(fill="x", padx=4, pady=3)

            def _enter(e, b=btn): b.configure(text_color=_C["primary"])
            def _leave(e, b=btn): b.configure(text_color=_C["text"])
            btn.bind("<Enter>", _enter)
            btn.bind("<Leave>", _leave)

    # ── ALERTS ──────────────────────────────────────────────────────────

    def _show_alert_placeholder(self):
        for w in self._alert_frame.winfo_children():
            w.destroy()
        ctk.CTkLabel(self._alert_frame,
                     text="🔒  Unlock the Vault to run security analysis.",
                     font=(FONT_FAMILY, 12),
                     text_color=_C["text_dim"]).pack(pady=24)

    def _refresh_alerts(self, stats: dict):
        for w in self._alert_frame.winfo_children():
            w.destroy()
        alerts = []
        if stats.get("weak"):
            alerts.append(("⚠️",  f"{stats['weak']} weak password(s)", "#EF4444"))
        if stats.get("duplicates"):
            alerts.append(("🔁", f"{stats['duplicates']} duplicate password(s)", "#F97316"))
        if stats.get("trash"):
            alerts.append(("🗑️", f"{stats['trash']} item(s) in Trash", _C["text_dim"]))

        if not alerts:
            ctk.CTkLabel(self._alert_frame,
                         text="✅  No security issues — great job!",
                         font=(FONT_FAMILY, 12, "bold"),
                         text_color=_C["primary"]).pack(pady=24)
            return

        for icon, msg, color in alerts:
            row = ctk.CTkFrame(self._alert_frame,
                               fg_color=_C["surface"],
                               corner_radius=RADIUS_MED)
            row.pack(fill="x", padx=4, pady=3)
            row.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(row, text=icon,
                         font=(FONT_FAMILY, 15)).grid(
                row=0, column=0, padx=(10, 6), pady=8)
            ctk.CTkLabel(row, text=msg, text_color=color,
                         font=(FONT_FAMILY, 12),
                         anchor="w").grid(
                row=0, column=1, sticky="ew", pady=8)
            ctk.CTkButton(
                row, text="Fix →", width=55,
                fg_color="transparent", hover_color=_C["surface"],
                text_color=color, font=(FONT_FAMILY, 11, "bold"),
                command=lambda: self.app.switch_tab("vault") if self.app else None,
            ).grid(row=0, column=2, padx=(0, 6))

    # ── TIP ROTATION ────────────────────────────────────────────────────

    def _rotate_tip(self):
        self._tip_idx = (self._tip_idx + 1) % len(_TIPS)
        if self._tip_lbl:
            try:
                self._tip_lbl.configure(text_color="#334155")
                self.after(200, lambda: self._tip_lbl.configure(
                    text=_TIPS[self._tip_idx],
                    text_color=_C["text_dim"],
                ))
            except Exception:
                pass
        try:
            self.after(6000, self._rotate_tip)
        except Exception:
            pass

    # ── STATS REFRESH ────────────────────────────────────────────────────

    def refresh_stats(self):
        vault_view = getattr(self.app, "views", {}).get("vault") if self.app else None
        if not vault_view or not hasattr(vault_view, "vault"):
            return
        vault = vault_view.vault
        if not vault._unlocked:
            for sc in self._stat_cards.values():
                try: sc._num.configure(text="🔒")
                except: pass
            self._show_alert_placeholder()
            return

        def _worker():
            stats = vault.get_vault_stats()
            score = vault.get_security_score()
            self.after(0, lambda: self._apply(stats, score))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply(self, stats: dict, score: dict):
        for key, card in self._stat_cards.items():
            card.set_value(stats.get(key, 0))
        self._refresh_alerts(stats)
        self._apply_score(score)

    # ── LANGUAGE ─────────────────────────────────────────────────────────

    def refresh_language(self, lang: str):
        anchor = "e" if is_rtl(lang) else "w"
        try:
            self.title_label.configure(
                text=t(lang, "dashboard.title"), anchor=anchor)
            self.subtitle_label.configure(
                text=t(lang, "dashboard.subtitle"), anchor=anchor)
        except Exception:
            pass
