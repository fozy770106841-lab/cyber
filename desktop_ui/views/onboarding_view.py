"""
desktop_ui/views/onboarding_view.py
=====================================
First-run onboarding wizard.  Shows automatically the very first time
CipherMaster Pro is launched (detected via a flag in AppSettings).

5 animated slides:
  1. Welcome — brand + tagline
  2. Vault   — Zero-Knowledge explained
  3. Files   — encrypt & shred workflow
  4. Privacy — steganography & notes
  5. Ready   — call to action

Navigation: Next / Back buttons + dot indicators.
The entire overlay sits on top of the main window as a CTkToplevel.
"""

import customtkinter as ctk

from desktop_ui.components.widgets import GlassCard, NeonButton
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_LARGE, RADIUS_MED

_C = COLORS

_SLIDES = [
    {
        "icon":    "🔒",
        "title":   "Welcome to CipherMaster Pro",
        "body":    (
            "Your all-in-one privacy suite — built on zero-knowledge principles.\n\n"
            "Everything stays on YOUR device. No cloud, no accounts, no telemetry.\n"
            "This quick tour will show you the 5 things you can do right now."
        ),
        "accent":  _C["primary"],
    },
    {
        "icon":    "🔐",
        "title":   "Zero-Knowledge Vault",
        "body":    (
            "Store passwords, TOTP codes and notes in an AES-256-GCM encrypted vault.\n\n"
            "Your master password is NEVER stored anywhere — not even a hash.\n"
            "Built-in Breach Check detects if any password appeared in known leaks."
        ),
        "accent":  "#7C3AED",
    },
    {
        "icon":    "📁",
        "title":   "File Encryption & Shredding",
        "body":    (
            "Encrypt any file or entire folder with AES-256-GCM in one click.\n\n"
            "Drag and drop files directly onto the File Encrypt tab — no browsing needed.\n"
            "After encrypting, shred the originals with 7-pass DoD secure deletion."
        ),
        "accent":  "#3B82F6",
    },
    {
        "icon":    "🖼️",
        "title":   "Steganography & Private Notes",
        "body":    (
            "Hide secret messages or files INSIDE innocent-looking PNG images.\n\n"
            "Keep encrypted notes that never touch any sync service or cloud storage.\n"
            "Everything uses AES-256-GCM — the same standard used by governments."
        ),
        "accent":  "#10B981",
    },
    {
        "icon":    "🚀",
        "title":   "You're Ready!",
        "body":    (
            "Start by opening the Vault and creating your master password.\n\n"
            "Key shortcuts:\n"
            "  Ctrl+L  — lock vault instantly\n"
            "  Ctrl+N  — new vault entry\n"
            "  Ctrl+1…9 — jump to any tab\n\n"
            "Stay safe. Stay private."
        ),
        "accent":  _C["primary"],
    },
]


def _lerp(c1: str, c2: str, t: float) -> str:
    try:
        r1,g1,b1 = int(c1[1:3],16),int(c1[3:5],16),int(c1[5:7],16)
        r2,g2,b2 = int(c2[1:3],16),int(c2[3:5],16),int(c2[5:7],16)
        r=int(r1+(r2-r1)*t); g=int(g1+(g2-g1)*t); b=int(b1+(b2-b1)*t)
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return c2


class OnboardingWizard(ctk.CTkToplevel):
    """
    Modal onboarding overlay.
    Usage::
        OnboardingWizard(parent_window, on_finish=lambda: ...)
    """

    def __init__(self, parent, on_finish=None):
        super().__init__(parent)
        self._on_finish = on_finish
        self._idx       = 0
        self._anim_job  = None

        self.title("Welcome — CipherMaster Pro")
        self.geometry("660x520")
        self.resizable(False, False)
        self.configure(fg_color=_C["bg"])
        self.transient(parent)
        self.grab_set()
        self.attributes("-topmost", True)

        # Centre over parent
        self.update_idletasks()
        px = parent.winfo_rootx() + (parent.winfo_width()  - 660) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - 520) // 2
        self.geometry(f"660x520+{px}+{py}")

        self._build()
        self._render_slide(0, animate=False)

    # ──────────────────────────────────────────────────────────────────
    # BUILD
    # ──────────────────────────────────────────────────────────────────
    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ── Top accent bar (colour changes per slide) ─────────────────
        self._accent_bar = ctk.CTkFrame(self, height=4, fg_color=_C["primary"],
                                         corner_radius=0)
        self._accent_bar.grid(row=0, column=0, sticky="ew")

        # ── Main card ─────────────────────────────────────────────────
        card = GlassCard(self)
        card.grid(row=1, column=0, sticky="nsew", padx=24, pady=16)
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, weight=1)

        # Icon
        self._icon_lbl = ctk.CTkLabel(card, text="",
                                       font=(FONT_FAMILY, 56))
        self._icon_lbl.grid(row=0, column=0, pady=(30, 6))

        # Title
        self._title_lbl = ctk.CTkLabel(
            card, text="",
            font=(FONT_FAMILY, 22, "bold"), text_color=_C["primary"],
        )
        self._title_lbl.grid(row=1, column=0, pady=(0, 10))

        # Body text
        self._body_lbl = ctk.CTkLabel(
            card, text="",
            font=(FONT_FAMILY, 13), text_color=_C["text_dim"],
            wraplength=520, justify="center",
        )
        self._body_lbl.grid(row=2, column=0, padx=30, sticky="n")

        # ── Dot indicators ────────────────────────────────────────────
        dot_row = ctk.CTkFrame(card, fg_color="transparent")
        dot_row.grid(row=3, column=0, pady=(10, 0))
        self._dots = []
        for i in range(len(_SLIDES)):
            d = ctk.CTkFrame(dot_row, width=8, height=8,
                              fg_color=_C["text_dim"], corner_radius=4)
            d.pack(side="left", padx=4)
            self._dots.append(d)

        # ── Progress bar ──────────────────────────────────────────────
        self._prog = ctk.CTkProgressBar(
            card, height=4, corner_radius=2,
            progress_color=_C["primary"], fg_color="#1E293B",
        )
        self._prog.set(0)
        self._prog.grid(row=4, column=0, sticky="ew", padx=30, pady=(8, 4))

        # ── Navigation buttons ────────────────────────────────────────
        nav = ctk.CTkFrame(card, fg_color="transparent")
        nav.grid(row=5, column=0, sticky="ew", padx=30, pady=(4, 24))
        nav.grid_columnconfigure(1, weight=1)

        self._skip_btn = ctk.CTkButton(
            nav, text="Skip", width=80,
            fg_color="transparent", hover_color=_C["surface"],
            text_color=_C["text_dim"], font=(FONT_FAMILY, 12),
            command=self._finish,
        )
        self._skip_btn.grid(row=0, column=0, sticky="w")

        self._back_btn = ctk.CTkButton(
            nav, text="← Back", width=100,
            fg_color=_C["surface"], hover_color="#334155",
            text_color=_C["text"], font=(FONT_FAMILY, 13),
            corner_radius=RADIUS_MED,
            command=self._prev,
        )
        self._back_btn.grid(row=0, column=1, padx=(0, 8), sticky="e")

        self._next_btn = NeonButton(
            nav, text="Next  →", width=120,
            command=self._next,
        )
        self._next_btn.grid(row=0, column=2, sticky="e")

    # ──────────────────────────────────────────────────────────────────
    # SLIDE RENDERING
    # ──────────────────────────────────────────────────────────────────
    def _render_slide(self, idx: int, animate: bool = True) -> None:
        slide = _SLIDES[idx]

        # Fade-out → update → fade-in
        if animate:
            self._fade(0.0, 1.0, False, lambda: self._apply_slide(slide, idx))
        else:
            self._apply_slide(slide, idx)

    def _apply_slide(self, slide: dict, idx: int) -> None:
        self._icon_lbl.configure(text=slide["icon"])
        self._title_lbl.configure(text=slide["title"],
                                   text_color=slide["accent"])
        self._body_lbl.configure(text=slide["body"])
        self._accent_bar.configure(fg_color=slide["accent"])

        # Progress
        self._prog.configure(progress_color=slide["accent"])
        self._prog.set((idx + 1) / len(_SLIDES))

        # Dots
        for i, dot in enumerate(self._dots):
            dot.configure(
                fg_color=slide["accent"] if i == idx else _C["text_dim"],
                width=16 if i == idx else 8,
            )

        # Buttons
        is_last = (idx == len(_SLIDES) - 1)
        self._next_btn.configure(
            text="🚀  Get Started!" if is_last else "Next  →",
            fg_color=slide["accent"] if is_last else _C["primary"],
        )
        self._back_btn.configure(state="normal" if idx > 0 else "disabled")
        self._skip_btn.configure(
            text="" if is_last else "Skip",
            state="disabled" if is_last else "normal",
        )

        # Fade back in
        self._fade(0.0, 1.0, True, None)

    # ──────────────────────────────────────────────────────────────────
    # FADE ANIMATION
    # ──────────────────────────────────────────────────────────────────
    def _fade(self, alpha: float, target: float,
              fade_in: bool, callback) -> None:
        if self._anim_job:
            try: self.after_cancel(self._anim_job)
            except: pass

        step = 0.12 if fade_in else -0.12

        def _tick(a=alpha):
            a = max(0.0, min(1.0, a + step))
            try:
                self.attributes("-alpha", a)
            except Exception:
                if callback: callback()
                return
            if (fade_in and a < target) or (not fade_in and a > target):
                self._anim_job = self.after(16, lambda: _tick(a))
            else:
                if callback: callback()

        _tick(alpha)

    # ──────────────────────────────────────────────────────────────────
    # NAVIGATION
    # ──────────────────────────────────────────────────────────────────
    def _next(self) -> None:
        if self._idx >= len(_SLIDES) - 1:
            self._finish()
            return
        self._idx += 1
        self._render_slide(self._idx)

    def _prev(self) -> None:
        if self._idx > 0:
            self._idx -= 1
            self._render_slide(self._idx)

    def _finish(self) -> None:
        try: self.destroy()
        except: pass
        if self._on_finish:
            self._on_finish()


def show_onboarding_if_needed(parent, settings, on_finish=None) -> bool:
    """
    Show the wizard only on first run.
    Returns True if wizard was shown, False if skipped.
    """
    if settings.get("onboarding_done", False):
        return False
    settings.set("onboarding_done", True)

    def _done():
        if on_finish:
            on_finish()

    OnboardingWizard(parent, on_finish=_done)
    return True
