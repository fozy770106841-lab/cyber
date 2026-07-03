"""
desktop_ui/views/password_gen_view.py
========================================
Password Generator screen with a live entropy/strength meter and an
alternate "memorable passphrase" mode.
"""
import customtkinter as ctk

from core import password_gen as pg
from desktop_ui.components.widgets import GlassCard, NeonButton, Toast, ShareWidget
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED

STRENGTH_COLORS = {
    "Very Weak": "#EF4444", "Weak": "#F97316", "Fair": "#EAB308",
    "Strong": "#22C55E", "Very Strong": "#00FFC2",
}


class PasswordGenView(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.mode = "password"
        self._build_ui()
        self._generate()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self, text="🎲 Password Generator", font=(FONT_FAMILY, 22, "bold"),
            text_color=COLORS["primary"],
        ).grid(row=0, column=0, sticky="w", padx=PAD, pady=(PAD, 6))

        mode_card = GlassCard(self)
        mode_card.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        mode_card.grid_columnconfigure(0, weight=1)
        self.mode_switch = ctk.CTkSegmentedButton(
            mode_card, values=["Random Password", "Passphrase"], command=self._on_mode_change,
            fg_color=COLORS["bg"], selected_color=COLORS["secondary"],
            selected_hover_color="#6D28D9", text_color=COLORS["text"],
        )
        self.mode_switch.set("Random Password")
        self.mode_switch.grid(row=0, column=0, padx=PAD, pady=PAD, sticky="ew")

        # ---- result display ----
        result_card = GlassCard(self)
        result_card.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        result_card.grid_columnconfigure(0, weight=1)

        self.result_box = ctk.CTkEntry(
            result_card, font=(FONT_FAMILY, 18, "bold"), justify="center",
            fg_color=COLORS["bg"], text_color=COLORS["primary"], corner_radius=RADIUS_MED,
            state="readonly",
        )
        self.result_box.grid(row=0, column=0, padx=PAD, pady=(PAD, 8), sticky="ew")

        btn_row = ctk.CTkFrame(result_card, fg_color="transparent")
        btn_row.grid(row=1, column=0, padx=PAD, pady=(0, 8), sticky="ew")
        btn_row.grid_columnconfigure((0, 1), weight=1)
        NeonButton(btn_row, text="🔄 Generate", command=self._generate).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkButton(
            btn_row, text="📋 Copy", command=self._copy,
            fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED,
        ).grid(row=0, column=1, padx=(6, 0), sticky="ew")

        self.strength_label = ctk.CTkLabel(result_card, text="", font=(FONT_FAMILY, 13, "bold"))
        self.strength_label.grid(row=2, column=0, padx=PAD, pady=(0, 4))

        self.strength_bar = ctk.CTkProgressBar(result_card, fg_color=COLORS["bg"], corner_radius=RADIUS_MED)
        self.strength_bar.set(0)
        self.strength_bar.grid(row=3, column=0, padx=PAD, pady=(0, PAD), sticky="ew")

        # ---- options (rebuilt per mode) ----
        self.options_card = GlassCard(self)
        self.options_card.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        self.options_card.grid_columnconfigure(0, weight=1)
        self._build_password_options()

        # ---- Share bar (text) — shown after password is generated ----
        self.share_widget = ShareWidget(self, mode="text")
        self.share_widget.grid(row=4, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        self.share_widget.grid_remove()

    def _build_password_options(self) -> None:
        for w in self.options_card.winfo_children():
            w.destroy()

        ctk.CTkLabel(self.options_card, text="Length", text_color=COLORS["text"]).grid(
            row=0, column=0, padx=(PAD, 10), pady=(PAD, 4), sticky="w"
        )
        self.length_slider = ctk.CTkSlider(
            self.options_card, from_=8, to=64, number_of_steps=56,
            progress_color=COLORS["primary"], button_color=COLORS["primary"],
            command=lambda v: self.length_value.configure(text=str(int(v))),
        )
        self.length_slider.set(16)
        self.length_slider.grid(row=0, column=1, padx=(0, 10), pady=(PAD, 4), sticky="ew")
        self.length_value = ctk.CTkLabel(self.options_card, text="16", width=30, text_color=COLORS["primary"])
        self.length_value.grid(row=0, column=2, padx=(0, PAD), pady=(PAD, 4))
        self.options_card.grid_columnconfigure(1, weight=1)

        self.upper_var = ctk.BooleanVar(value=True)
        self.lower_var = ctk.BooleanVar(value=True)
        self.digits_var = ctk.BooleanVar(value=True)
        self.symbols_var = ctk.BooleanVar(value=True)
        self.ambiguous_var = ctk.BooleanVar(value=False)

        check_row = ctk.CTkFrame(self.options_card, fg_color="transparent")
        check_row.grid(row=1, column=0, columnspan=3, padx=PAD, pady=(4, PAD), sticky="ew")
        for text, var in [
            ("A-Z", self.upper_var), ("a-z", self.lower_var),
            ("0-9", self.digits_var), ("!@#", self.symbols_var),
        ]:
            ctk.CTkCheckBox(
                check_row, text=text, variable=var, text_color=COLORS["text"],
                fg_color=COLORS["primary"], checkmark_color="#0B0F19",
            ).pack(side="left", padx=8)
        ctk.CTkCheckBox(
            check_row, text="Exclude ambiguous (Il1O0)", variable=self.ambiguous_var,
            text_color=COLORS["text_dim"], fg_color=COLORS["secondary"],
        ).pack(side="left", padx=8)

    def _build_passphrase_options(self) -> None:
        for w in self.options_card.winfo_children():
            w.destroy()
        self.options_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self.options_card, text="Word Count", text_color=COLORS["text"]).grid(
            row=0, column=0, padx=(PAD, 10), pady=PAD, sticky="w"
        )
        self.word_count_slider = ctk.CTkSlider(
            self.options_card, from_=3, to=10, number_of_steps=7,
            progress_color=COLORS["primary"], button_color=COLORS["primary"],
            command=lambda v: self.word_count_value.configure(text=str(int(v))),
        )
        self.word_count_slider.set(5)
        self.word_count_slider.grid(row=0, column=1, padx=(0, 10), pady=PAD, sticky="ew")
        self.word_count_value = ctk.CTkLabel(self.options_card, text="5", width=30, text_color=COLORS["primary"])
        self.word_count_value.grid(row=0, column=2, padx=(0, PAD), pady=PAD)

    def _on_mode_change(self, value: str) -> None:
        self.mode = "password" if value == "Random Password" else "passphrase"
        if self.mode == "password":
            self._build_password_options()
        else:
            self._build_passphrase_options()
        self._generate()

    def _generate(self) -> None:
        if self.mode == "password":
            length = int(self.length_slider.get())
            ok, res = pg.generate_password(
                length=length,
                use_upper=self.upper_var.get(), use_lower=self.lower_var.get(),
                use_digits=self.digits_var.get(), use_symbols=self.symbols_var.get(),
                exclude_ambiguous=self.ambiguous_var.get(),
            )
        else:
            count = int(self.word_count_slider.get())
            ok, res = pg.generate_passphrase(word_count=count)

        if not ok:
            Toast.show(self.winfo_toplevel(), f"❌ {res}", "error")
            return

        self.result_box.configure(state="normal")
        self.result_box.delete(0, "end")
        self.result_box.insert(0, res["password"])
        self.result_box.configure(state="readonly")

        strength = res["strength"]
        color = STRENGTH_COLORS.get(strength, COLORS["text_dim"])
        self.strength_label.configure(text=f"{strength} — {res['bits']} bits of entropy", text_color=color)
        pct = min(res["bits"] / 128, 1.0)
        self.strength_bar.configure(progress_color=color)
        self.strength_bar.set(pct)

        # Update share bar
        self.share_widget.set_text(res["password"])

    def _copy(self) -> None:
        value = self.result_box.get()
        self.clipboard_clear()
        self.clipboard_append(value)
        Toast.show(self.winfo_toplevel(), "📋 Copied to clipboard", "success")
