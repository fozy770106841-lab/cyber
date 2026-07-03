"""
desktop_ui/views/cipher_view.py
================================
The "Cipher View" — the main workbench. Lets the user pick any algorithm
registered in core.ciphers.CIPHER_REGISTRY, fill in only the parameters
that specific cipher needs (dynamically generated), and run encrypt/decrypt.

This view NEVER duplicates crypto logic — it only calls core.ciphers
functions and renders the returned (success, data_or_error) tuple.
"""

import customtkinter as ctk

from core import ciphers as c
from desktop_ui.components.widgets import GlassCard, NeonButton, Toast, ShareWidget
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED

# Display order in the dropdown. RSA is excluded — it needs a dedicated
# keypair-generation flow, not a single stateless encrypt/decrypt call.
CIPHER_ORDER = [
    "caesar", "rot13", "atbash", "vigenere", "affine", "railfence",
    "playfair", "polybius", "beaufort", "autokey", "substitution", "aes256gcm",
]

# Ciphers where Encrypt/Decrypt is meaningless (reciprocal or N/A) —
# the action switch gets disabled for these.
NO_ACTION_CIPHERS = {"rot13", "atbash", "polybius", "beaufort"}


class CipherView(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.current_cipher = CIPHER_ORDER[0]
        self.key_entries: dict[str, ctk.CTkEntry] = {}
        self.key_placeholders: dict[str, str] = {}

        self._build_ui()
        self._on_cipher_change(self.current_cipher)

    # ------------------------------------------------------------------
    # LAYOUT
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(
            self, text="🔐 Cipher Workbench", font=(FONT_FAMILY, 22, "bold"),
            text_color=COLORS["primary"],
        ).grid(row=0, column=0, sticky="w", padx=PAD, pady=(PAD, 6))

        # ---- selector row: which cipher + encrypt/decrypt ----
        selector_card = GlassCard(self)
        selector_card.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        selector_card.grid_columnconfigure((0, 1), weight=1)

        labels = [c.CIPHER_REGISTRY[k]["label"] for k in CIPHER_ORDER]
        self.cipher_menu = ctk.CTkOptionMenu(
            selector_card, values=labels, command=self._on_label_change,
            fg_color=COLORS["bg"], button_color=COLORS["secondary"],
            button_hover_color="#6D28D9", corner_radius=RADIUS_MED,
        )
        self.cipher_menu.grid(row=0, column=0, padx=PAD, pady=PAD, sticky="ew")

        self.action_switch = ctk.CTkSegmentedButton(
            selector_card, values=["Encrypt", "Decrypt"],
            fg_color=COLORS["bg"], selected_color=COLORS["primary"],
            selected_hover_color="#00D9A8", unselected_color=COLORS["bg"],
            text_color="#0B0F19",
        )
        self.action_switch.set("Encrypt")
        self.action_switch.grid(row=0, column=1, padx=PAD, pady=PAD, sticky="ew")

        # ---- dynamic parameters card (rebuilt per-cipher) ----
        self.params_card = GlassCard(self)
        self.params_card.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        self.params_card.grid_columnconfigure(1, weight=1)

        # ---- input / output card ----
        io_card = GlassCard(self)
        io_card.grid(row=3, column=0, sticky="nsew", padx=PAD, pady=(0, PAD))
        io_card.grid_columnconfigure(0, weight=1)
        io_card.grid_rowconfigure(1, weight=1)
        io_card.grid_rowconfigure(4, weight=1)

        ctk.CTkLabel(
            io_card, text="Input", text_color=COLORS["text_dim"], font=(FONT_FAMILY, 12),
        ).grid(row=0, column=0, sticky="w", padx=PAD, pady=(PAD, 0))
        self.input_box = ctk.CTkTextbox(
            io_card, height=90, corner_radius=RADIUS_MED,
            fg_color=COLORS["bg"], text_color=COLORS["text"],
        )
        self.input_box.grid(row=1, column=0, sticky="nsew", padx=PAD, pady=(4, PAD))

        self.run_btn = NeonButton(io_card, text="Run ▶", command=self._on_run)
        self.run_btn.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(0, PAD))

        ctk.CTkLabel(
            io_card, text="Output", text_color=COLORS["text_dim"], font=(FONT_FAMILY, 12),
        ).grid(row=3, column=0, sticky="w", padx=PAD, pady=(0, 0))
        self.output_box = ctk.CTkTextbox(
            io_card, height=90, corner_radius=RADIUS_MED,
            fg_color=COLORS["bg"], text_color=COLORS["primary"],
        )
        self.output_box.grid(row=4, column=0, sticky="nsew", padx=PAD, pady=(4, PAD))
        self.output_box.configure(state="disabled")

        # ---- Share bar (text mode) — revealed after a successful run ----
        self.share_widget = ShareWidget(self, mode="text")
        self.share_widget.grid(row=4, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        self.share_widget.grid_remove()  # hidden until first result

    # ------------------------------------------------------------------
    # DYNAMIC PARAMETER FIELDS
    # ------------------------------------------------------------------
    def _label_to_key(self, label: str) -> str:
        for k in CIPHER_ORDER:
            if c.CIPHER_REGISTRY[k]["label"] == label:
                return k
        return CIPHER_ORDER[0]

    def _on_label_change(self, label: str) -> None:
        self._on_cipher_change(self._label_to_key(label))

    def _on_cipher_change(self, cipher_key: str) -> None:
        self.current_cipher = cipher_key
        needs_key = c.CIPHER_REGISTRY[cipher_key]["needs_key"]

        self.action_switch.configure(
            state="disabled" if cipher_key in NO_ACTION_CIPHERS else "normal"
        )

        for widget in self.params_card.winfo_children():
            widget.destroy()
        self.key_entries.clear()
        self.key_placeholders.clear()

        row = 0
        if needs_key == "int":
            if cipher_key == "caesar":
                self._add_param_field("Shift", "shift", "3", row)
            else:  # railfence
                self._add_param_field("Number of Rails", "rails", "3", row)
        elif needs_key == "alpha":
            self._add_param_field("Key (letters only)", "key", "KEY", row)
        elif needs_key == "a,b":
            self._add_param_field("Value 'a' (coprime with 26)", "a", "5", row)
            self._add_param_field("Value 'b'", "b", "8", row + 1)
        elif needs_key == "alpha26":
            self._add_param_field(
                "26-letter substitution alphabet", "key",
                "QWERTYUIOPASDFGHJKLZXCVBNM", row,
            )
        elif needs_key == "password":
            self._add_param_field("Master Password", "password", "MasterPass123!", row, show="*")
        # needs_key is None -> no extra fields for this cipher

        if not self.params_card.winfo_children():
            ctk.CTkLabel(
                self.params_card, text="No extra parameters needed for this cipher.",
                text_color=COLORS["text_dim"],
            ).grid(row=0, column=0, padx=PAD, pady=PAD, sticky="w")

    def _add_param_field(self, label_text: str, field_key: str, placeholder: str, row: int, show=None) -> None:
        ctk.CTkLabel(self.params_card, text=label_text, text_color=COLORS["text"]).grid(
            row=row, column=0, padx=(PAD, 8), pady=10, sticky="w"
        )
        entry = ctk.CTkEntry(
            self.params_card, placeholder_text=placeholder,
            fg_color=COLORS["bg"], corner_radius=RADIUS_MED, show=show,
        )
        entry.grid(row=row, column=1, padx=(0, PAD), pady=10, sticky="ew")
        self.key_entries[field_key] = entry
        self.key_placeholders[field_key] = placeholder

    # ------------------------------------------------------------------
    # RUN
    # ------------------------------------------------------------------
    def _collect_kwargs(self) -> tuple[bool, dict]:
        """Reads every dynamic entry, falling back to its placeholder if empty."""
        kwargs = {}
        try:
            for field_key, entry in self.key_entries.items():
                raw = entry.get().strip()
                value = raw if raw else self.key_placeholders.get(field_key, "")
                if field_key in ("shift", "rails", "a", "b"):
                    kwargs[field_key] = int(value)
                else:
                    kwargs[field_key] = value
            return True, kwargs
        except ValueError:
            return False, {}

    def _on_run(self) -> None:
        text = self.input_box.get("1.0", "end").rstrip("\n")
        if not text:
            self._set_output("Please enter some input text first.", ok=False)
            return

        action = "encrypt" if self.action_switch.get() == "Encrypt" else "decrypt"
        ok, kwargs = self._collect_kwargs()
        if not ok:
            self._set_output("One of the parameters above must be a valid number.", ok=False)
            return

        success, result = c.run_cipher(self.current_cipher, action, text, **kwargs)
        self._set_output(result, success)

    def _set_output(self, result, ok: bool) -> None:
        self.output_box.configure(state="normal")
        self.output_box.delete("1.0", "end")
        self.output_box.insert("1.0", str(result))
        self.output_box.configure(text_color=COLORS["primary"] if ok else COLORS["error"])
        self.output_box.configure(state="disabled")
        # Update share bar
        if ok:
            self.share_widget.set_text(str(result))
        else:
            self.share_widget.clear()
        Toast.show(
            self.winfo_toplevel(),
            "✅ Done" if ok else "❌ Failed",
            "success" if ok else "error",
        )
