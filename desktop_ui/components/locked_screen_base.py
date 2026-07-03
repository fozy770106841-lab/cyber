"""
desktop_ui/components/locked_screen_base.py
==============================================
Shared base class for any screen that's gated behind its own master
password (currently: Vault and Notes). Both used to duplicate nearly
identical "Create Password" / "Unlock" / "Lock" rendering — this base
class extracts that common boilerplate so each concrete view only has to
implement the parts that are actually different (its manager object and
its main/unlocked-state UI).

USAGE CONTRACT for subclasses:
    - self.manager must expose: is_initialized(), is_unlocked(),
      setup_master_password(pw) -> (ok, msg), unlock(pw) -> (ok, msg), lock()
    - Override `screen_title` (e.g. "Vault" / "Notes") and `screen_icon`.
    - Override `_render_main()` to build the unlocked-state UI.
    - Call `self._render()` whenever the manager's lock state changes.

This intentionally does NOT cover Vault's Panic Password handling — that's
unique enough (and security-critical enough) to stay explicit in
VaultView rather than being abstracted into a generic base class.
"""

import customtkinter as ctk

from core.password_gen import calculate_entropy
from desktop_ui.components.widgets import GlassCard, NeonButton, Toast
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED

STRENGTH_COLORS = {
    "Very Weak": "#EF4444", "Weak": "#F97316", "Fair": "#EAB308",
    "Strong": "#22C55E", "Very Strong": "#00FFC2",
}
MIN_RECOMMENDED_BITS = 60.0  # matches the "Strong" threshold used elsewhere (e.g. find_weak_passwords)


class LockedScreenBase(ctk.CTkFrame):
    screen_title = "Screen"
    screen_icon = "🔒"

    def __init__(self, master, manager, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.manager = manager

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=0, column=0, sticky="nsew")
        self.body.grid_columnconfigure(0, weight=1)
        self.body.grid_rowconfigure(0, weight=1)

        self._render()

    # ------------------------------------------------------------------
    def _clear_body(self) -> None:
        self.body.grid_rowconfigure(1, weight=0)
        for w in self.body.winfo_children():
            w.destroy()

    def _render(self) -> None:
        self._clear_body()
        if not self.manager.is_initialized():
            self._render_setup()
        elif not self.manager.is_unlocked():
            self._render_unlock()
        else:
            self._render_main()

    # ------------------------------------------------------------------
    # STATE 1: SETUP — identical flow for Vault and Notes. Includes a live
    # strength meter since this ONE password ends up protecting everything
    # else — a weak master password undermines all the AES-256-GCM/PBKDF2
    # work happening underneath it.
    # ------------------------------------------------------------------
    def _render_setup(self) -> None:
        card = GlassCard(self.body)
        card.grid(row=0, column=0)

        ctk.CTkLabel(
            card, text=f"{self.screen_icon} Create Your {self.screen_title}",
            font=(FONT_FAMILY, 20, "bold"), text_color=COLORS["primary"],
        ).grid(row=0, column=0, padx=40, pady=(30, 16))

        self.setup_pw = ctk.CTkEntry(
            card, show="*", placeholder_text=f"{self.screen_title} password",
            fg_color=COLORS["bg"], corner_radius=RADIUS_MED, width=240,
        )
        self.setup_pw.grid(row=1, column=0, padx=40, pady=8)
        self.setup_pw.bind("<KeyRelease>", lambda e: self._update_strength_meter())
        self.setup_pw.bind("<Return>", lambda e: self._on_setup())

        self.strength_label = ctk.CTkLabel(card, text="", font=(FONT_FAMILY, 11, "bold"))
        self.strength_label.grid(row=2, column=0, padx=40, pady=(2, 0), sticky="w")
        self.strength_bar = ctk.CTkProgressBar(card, width=240, height=6, corner_radius=4, fg_color=COLORS["bg"])
        self.strength_bar.set(0)
        self.strength_bar.grid(row=3, column=0, padx=40, pady=(4, 8))

        self.setup_status = ctk.CTkLabel(card, text="", text_color=COLORS["error"], wraplength=240)
        self.setup_status.grid(row=4, column=0, padx=40, pady=(4, 0))

        NeonButton(card, text="Create", command=self._on_setup).grid(
            row=5, column=0, padx=40, pady=(16, 30), sticky="ew"
        )

    def _update_strength_meter(self) -> None:
        pw = self.setup_pw.get()
        if not pw:
            self.strength_label.configure(text="")
            self.strength_bar.set(0)
            return
        scored = calculate_entropy(pw)
        color = STRENGTH_COLORS.get(scored["strength"], COLORS["text_dim"])
        self.strength_label.configure(text=f"{scored['strength']} — {scored['bits']} bits", text_color=color)
        self.strength_bar.configure(progress_color=color)
        self.strength_bar.set(min(scored["bits"] / 128, 1.0))

    def _on_setup(self) -> None:
        pw = self.setup_pw.get()

        # Soft warning, not a hard block: a Zero-Knowledge vault has NO
        # recovery if the user forgets their password, so we don't want to
        # be paternalistic about what they choose — just make the risk
        # impossible to miss before they commit to it.
        scored = calculate_entropy(pw) if pw else {"bits": 0, "strength": "Very Weak"}
        if scored["bits"] < MIN_RECOMMENDED_BITS and not getattr(self, "_weak_pw_confirmed", False):
            from tkinter import messagebox
            proceed = messagebox.askyesno(
                "Weak Password",
                f"This password is rated '{scored['strength']}' ({scored['bits']} bits).\n\n"
                f"Since there is NO password recovery, a weak master password is a real risk — "
                f"anyone who guesses it gets everything inside.\n\nUse it anyway?",
            )
            if not proceed:
                return
            self._weak_pw_confirmed = True

        ok, res = self.manager.setup_master_password(pw)
        if not ok:
            self.setup_status.configure(text=str(res))
            return
        Toast.show(self.winfo_toplevel(), f"✅ {self.screen_title} created", "success")
        self._render()

    # ------------------------------------------------------------------
    # STATE 2: UNLOCK — subclasses may override _check_panic() to inject
    # extra logic (Vault uses this hook for its Panic Password check)
    # before the normal unlock attempt runs.
    # ------------------------------------------------------------------
    def _render_unlock(self) -> None:
        card = GlassCard(self.body)
        card.grid(row=0, column=0)

        ctk.CTkLabel(
            card, text=f"{self.screen_icon} {self.screen_title} Locked",
            font=(FONT_FAMILY, 20, "bold"), text_color=COLORS["primary"],
        ).grid(row=0, column=0, padx=40, pady=(30, 16))

        self.unlock_pw = ctk.CTkEntry(
            card, show="*", placeholder_text=f"{self.screen_title} password",
            fg_color=COLORS["bg"], corner_radius=RADIUS_MED, width=240,
        )
        self.unlock_pw.grid(row=1, column=0, padx=40, pady=8)
        self.unlock_pw.bind("<Return>", lambda e: self._on_unlock())

        self.unlock_status = ctk.CTkLabel(card, text="", text_color=COLORS["error"])
        self.unlock_status.grid(row=2, column=0, padx=40, pady=(4, 0))

        NeonButton(card, text="Unlock", command=self._on_unlock).grid(
            row=3, column=0, padx=40, pady=(16, 30), sticky="ew"
        )

    def _check_panic(self, candidate: str) -> bool:
        """Hook for subclasses (Vault) that need a panic-password check
        BEFORE the normal unlock attempt. Default: no panic mechanism."""
        return False

    def _on_unlock(self) -> None:
        candidate = self.unlock_pw.get()
        if self._check_panic(candidate):
            return  # subclass handled it (e.g. triggered a wipe + exit)

        ok, res = self.manager.unlock(candidate)
        if not ok:
            self.unlock_status.configure(text=str(res))
            return
        self._render()

    # ------------------------------------------------------------------
    # STATE 3: MAIN — must be implemented by the concrete subclass.
    # ------------------------------------------------------------------
    def _render_main(self) -> None:
        raise NotImplementedError("Subclasses must implement _render_main().")

    def _on_lock(self) -> None:
        self.manager.lock()
        self._render()
