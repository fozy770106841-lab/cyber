"""
desktop_ui/views/integrity_view.py
=====================================
File Integrity Checker screen — record SHA-256 hashes of files/folders and
verify them later to detect tampering or corruption.
"""
import os
from tkinter import filedialog

import customtkinter as ctk

from core import integrity as ig
from desktop_ui.components.widgets import GlassCard, NeonButton, Toast
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED


class IntegrityView(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.checker = ig.IntegrityChecker()
        self.selected_path = None
        self._build_ui()
        self._refresh_list()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(self, text="✅ File Integrity Checker", font=(FONT_FAMILY, 22, "bold"),
                     text_color=COLORS["primary"]).grid(row=0, column=0, sticky="w", padx=PAD, pady=(PAD, 6))

        pick_card = GlassCard(self)
        pick_card.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        pick_card.grid_columnconfigure(0, weight=1)
        self.path_label = ctk.CTkLabel(pick_card, text="No file/folder selected.",
                                        text_color=COLORS["text_dim"], anchor="w")
        self.path_label.grid(row=0, column=0, padx=PAD, pady=(PAD, 8), sticky="ew")

        btn_row = ctk.CTkFrame(pick_card, fg_color="transparent")
        btn_row.grid(row=1, column=0, padx=PAD, pady=(0, PAD), sticky="w")
        ctk.CTkButton(btn_row, text="Browse File…", command=self._browse_file,
                      fg_color=COLORS["surface"], hover_color=COLORS["secondary"],
                      corner_radius=RADIUS_MED).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btn_row, text="Browse Folder…", command=self._browse_folder,
                      fg_color=COLORS["surface"], hover_color=COLORS["secondary"],
                      corner_radius=RADIUS_MED).pack(side="left")

        action_card = GlassCard(self)
        action_card.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        action_card.grid_columnconfigure((0, 1), weight=1)
        NeonButton(action_card, text="📌 Record Hash", command=self._on_record).grid(
            row=0, column=0, padx=(PAD, 6), pady=PAD, sticky="ew")
        ctk.CTkButton(action_card, text="🔍 Verify", command=self._on_verify,
                      fg_color=COLORS["secondary"], hover_color="#6D28D9",
                      corner_radius=RADIUS_MED).grid(row=0, column=1, padx=(6, PAD), pady=PAD, sticky="ew")

        self.status_label = ctk.CTkLabel(self, text="", text_color=COLORS["text_dim"],
                                          wraplength=600, justify="left")
        self.status_label.grid(row=3, column=0, sticky="nw", padx=PAD, pady=(0, 8))

        ctk.CTkLabel(self, text="Recorded Files", font=(FONT_FAMILY, 14, "bold"),
                     text_color=COLORS["text_dim"]).grid(row=4, column=0, sticky="w", padx=PAD)
        self.list_frame = ctk.CTkScrollableFrame(self, fg_color=COLORS["surface"], corner_radius=20, label_text="")
        self.list_frame.grid(row=5, column=0, sticky="nsew", padx=PAD, pady=(4, PAD))
        self.grid_rowconfigure(5, weight=1)
        self.list_frame.grid_columnconfigure(0, weight=1)

    def _browse_file(self):
        path = filedialog.askopenfilename(title="Select a file")
        if path:
            self.selected_path = path
            self.path_label.configure(text=path)

    def _browse_folder(self):
        path = filedialog.askdirectory(title="Select a folder")
        if path:
            self.selected_path = path
            self.path_label.configure(text=path)

    def _on_record(self):
        if not self.selected_path:
            Toast.show(self.winfo_toplevel(), "⚠️ Select a file or folder first.", "error")
            return
        if os.path.isdir(self.selected_path):
            ok, res = self.checker.record_folder(self.selected_path)
            msg = f"✅ Recorded {res['recorded']}/{res['total']} files." if ok else f"❌ {res}"
        else:
            ok, res = self.checker.record(self.selected_path)
            msg = f"✅ Recorded — SHA-256: {res['sha256'][:32]}…" if ok else f"❌ {res}"
        self.status_label.configure(text=msg, text_color=COLORS["primary"] if ok else COLORS["error"])
        Toast.show(self.winfo_toplevel(), "✅ Recorded" if ok else "❌ Failed", "success" if ok else "error")
        self._refresh_list()

    def _on_verify(self):
        if not self.selected_path:
            Toast.show(self.winfo_toplevel(), "⚠️ Select a file or folder first.", "error")
            return
        if os.path.isdir(self.selected_path):
            ok, res = self.checker.verify_folder(self.selected_path)
            if ok:
                msg = f"Verified {res['total']} files — ✅ {res['passed']} passed, ❌ {res['failed']} failed."
                color = COLORS["primary"] if res["failed"] == 0 else COLORS["error"]
            else:
                msg, color = str(res), COLORS["error"]
        else:
            ok, res = self.checker.verify(self.selected_path)
            if ok and res["ok"]:
                msg, color = f"✅ MATCH — file is unmodified since recording.", COLORS["primary"]
            elif ok:
                msg = (f"❌ MISMATCH — file has changed!\n"
                       f"Stored:  {res['stored_sha256']}\n"
                       f"Current: {res['current_sha256']}")
                color = COLORS["error"]
            else:
                msg, color = str(res), COLORS["error"]
        self.status_label.configure(text=msg, text_color=color)
        Toast.show(self.winfo_toplevel(), "Verified", "success" if color == COLORS["primary"] else "error")

    def _refresh_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        ok, records = self.checker.list_records()
        if not ok or not records:
            ctk.CTkLabel(self.list_frame, text="No recorded hashes yet.",
                         text_color=COLORS["text_dim"]).pack(pady=20)
            return
        for r in records[:50]:  # cap rendering for very large lists
            row = ctk.CTkFrame(self.list_frame, fg_color=COLORS["bg"], corner_radius=RADIUS_MED)
            row.pack(fill="x", padx=10, pady=4)
            row.grid_columnconfigure(0, weight=1)
            name = os.path.basename(r["path"])
            ctk.CTkLabel(row, text=f"📄 {name}", text_color=COLORS["text"], anchor="w").grid(
                row=0, column=0, padx=14, pady=8, sticky="w")
            ctk.CTkLabel(row, text=r["recorded_at"][:19], text_color=COLORS["text_dim"],
                         font=(FONT_FAMILY, 10)).grid(row=0, column=1, padx=14, pady=8)
