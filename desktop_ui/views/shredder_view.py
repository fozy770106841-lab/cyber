"""
desktop_ui/views/shredder_view.py
==================================
The "Secure Shredder" screen. Lets the user pick a file or folder,
choose the number of overwrite passes (1-35), confirm, and run the
7-pass (DoD 5220.22-M) deletion asynchronously with a live progress bar.

DESIGN DECISION - double confirmation:
    Shredding is irreversible. The UI enforces:
      1. A checkbox "I understand this is permanent and cannot be undone."
      2. A standard messagebox.askyesno() dialog before starting.
    Both must be passed before the shred actually begins.
"""

import os
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import shredder as sh
from desktop_ui.components.widgets import DangerButton, GlassCard, Toast
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED


class ShredderView(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.selected_path: str | None = None
        self._confirm_var = ctk.BooleanVar(value=False)
        self._build_ui()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)

        # ---- header ----
        ctk.CTkLabel(
            self, text="🗑️ Secure Shredder", font=(FONT_FAMILY, 22, "bold"),
            text_color=COLORS["error"],
        ).grid(row=0, column=0, sticky="w", padx=PAD, pady=(PAD, 2))
        ctk.CTkLabel(
            self,
            text="Overwrites every byte multiple times before deletion.\nData CANNOT be recovered afterwards.",
            font=(FONT_FAMILY, 12), text_color=COLORS["text_dim"],
        ).grid(row=1, column=0, sticky="w", padx=PAD, pady=(0, PAD))

        # ---- path picker ----
        pick_card = GlassCard(self, border_color=COLORS["error"])
        pick_card.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        pick_card.grid_columnconfigure(0, weight=1)

        self.path_label = ctk.CTkLabel(
            pick_card, text="No file or folder selected.", text_color=COLORS["text_dim"], anchor="w",
        )
        self.path_label.grid(row=0, column=0, padx=PAD, pady=(PAD, 4), sticky="ew")

        btn_row = ctk.CTkFrame(pick_card, fg_color="transparent")
        btn_row.grid(row=1, column=0, padx=PAD, pady=(0, PAD), sticky="w")

        ctk.CTkButton(
            btn_row, text="Browse File…", command=self._on_browse_file,
            fg_color=COLORS["surface"], hover_color=COLORS["secondary"], corner_radius=RADIUS_MED,
        ).pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            btn_row, text="Browse Folder…", command=self._on_browse_folder,
            fg_color=COLORS["surface"], hover_color=COLORS["secondary"], corner_radius=RADIUS_MED,
        ).pack(side="left")

        # ---- passes slider ----
        opts_card = GlassCard(self)
        opts_card.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        opts_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            opts_card, text="Overwrite Passes", text_color=COLORS["text"],
        ).grid(row=0, column=0, padx=(PAD, 10), pady=PAD, sticky="w")

        self.passes_slider = ctk.CTkSlider(
            opts_card, from_=1, to=35, number_of_steps=34,
            progress_color=COLORS["error"], button_color=COLORS["error"],
            command=self._on_slider_change,
        )
        self.passes_slider.set(7)
        self.passes_slider.grid(row=0, column=1, padx=(0, 10), pady=PAD, sticky="ew")

        self.passes_label = ctk.CTkLabel(
            opts_card, text="7 passes (DoD 5220.22-M)",
            text_color=COLORS["error"], font=(FONT_FAMILY, 13, "bold"), width=200,
        )
        self.passes_label.grid(row=0, column=2, padx=(0, PAD), pady=PAD)

        # ---- confirmation checkbox ----
        confirm_card = GlassCard(self, border_color=COLORS["error"])
        confirm_card.grid(row=4, column=0, sticky="ew", padx=PAD, pady=(0, PAD))

        ctk.CTkCheckBox(
            confirm_card,
            text="I understand this is PERMANENT and CANNOT be undone. All selected data will be destroyed.",
            variable=self._confirm_var, command=self._on_confirm_toggle,
            text_color=COLORS["text"],
            fg_color=COLORS["error"], hover_color="#C53030", checkmark_color="#FFFFFF",
        ).pack(padx=PAD, pady=PAD, anchor="w")

        # ---- run + progress ----
        run_card = GlassCard(self, border_color=COLORS["error"])
        run_card.grid(row=5, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        run_card.grid_columnconfigure(0, weight=1)

        self.run_btn = DangerButton(
            run_card, text="🗑️ Shred Now", command=self._on_run, state="disabled",
        )
        self.run_btn.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 8))

        self.progress_bar = ctk.CTkProgressBar(
            run_card, progress_color=COLORS["error"], fg_color=COLORS["bg"], corner_radius=RADIUS_MED,
        )
        self.progress_bar.set(0)
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, 8))

        self.status_label = ctk.CTkLabel(
            run_card, text="", text_color=COLORS["text_dim"], wraplength=560, justify="left",
        )
        self.status_label.grid(row=2, column=0, sticky="w", padx=PAD, pady=(0, PAD))

    # ------------------------------------------------------------------
    def _on_browse_file(self) -> None:
        path = filedialog.askopenfilename(title="Select a file to shred permanently")
        if path:
            self.selected_path = path
            self.path_label.configure(text=path)
            self._reset_progress()

    def _on_browse_folder(self) -> None:
        path = filedialog.askdirectory(title="Select a folder to shred permanently")
        if path:
            self.selected_path = path
            self.path_label.configure(text=path)
            self._reset_progress()

    def _on_slider_change(self, value: float) -> None:
        passes = int(value)
        if passes == 1:
            label = "1 pass (fastest, least secure)"
        elif passes == 3:
            label = "3 passes"
        elif passes == 7:
            label = "7 passes (DoD 5220.22-M)"
        elif passes >= 35:
            label = "35 passes (slowest)"
        else:
            label = f"{passes} passes"
        self.passes_label.configure(text=label)

    def _on_confirm_toggle(self) -> None:
        state = "normal" if self._confirm_var.get() else "disabled"
        self.run_btn.configure(state=state)

    def _on_run(self) -> None:
        if not self.selected_path or not os.path.exists(self.selected_path):
            Toast.show(self.winfo_toplevel(), "⚠️ Select a valid file or folder first.", "error")
            return

        passes = int(self.passes_slider.get())

        confirmed = messagebox.askyesno(
            "Final Confirmation — No Undo",
            f"Permanently destroy:\n\n  {self.selected_path}\n\n"
            f"  {passes} overwrite pass{'es' if passes > 1 else ''}\n\n"
            "There is NO undo. Proceed?",
        )
        if not confirmed:
            return

        self._start_run()
        sh.shred_path_async(
            self.selected_path, passes=passes,
            on_complete=lambda ok, res: self.after(0, self._on_finished, ok, res),
            on_progress=lambda d, t: self.after(0, self._update_progress, d, t),
        )

    def _start_run(self) -> None:
        self.run_btn.configure(state="disabled", text="Shredding…")
        self.progress_bar.set(0)
        self.status_label.configure(text="Working…", text_color=COLORS["text_dim"])

    def _update_progress(self, done: int, total: int) -> None:
        pct = (done / total) if total else 0
        self.progress_bar.set(pct)
        self.status_label.configure(text=f"{int(pct * 100)}%")

    def _on_finished(self, ok: bool, result) -> None:
        self.run_btn.configure(state="normal", text="🗑️ Shred Now")
        self._confirm_var.set(False)
        if ok:
            self.progress_bar.set(1)
            if isinstance(result, dict):
                files = result.get("files_shredded")
                info = (
                    f"✅ {files} file(s) — {result['bytes_wiped']:,} bytes destroyed in {result['passes']} passes."
                    if files is not None
                    else f"✅ {result['bytes_wiped']:,} bytes destroyed in {result['passes']} passes."
                )
            else:
                info = "✅ Done."
            self.status_label.configure(text=info, text_color=COLORS["primary"])
            self.selected_path = None
            self.path_label.configure(text="No file or folder selected.")
            Toast.show(self.winfo_toplevel(), "✅ Shredded permanently", "success")
        else:
            self.status_label.configure(text=f"❌ {result}", text_color=COLORS["error"])
            Toast.show(self.winfo_toplevel(), "❌ Failed", "error")

    def _reset_progress(self) -> None:
        self.progress_bar.set(0)
        self.status_label.configure(text="")
