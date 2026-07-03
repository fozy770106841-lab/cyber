"""
desktop_ui/views/stego_view.py
================================
The "Steganography" screen, rebuilt around the in-app Workspace
(core/workspace.py) — same philosophy as file_crypto_view.py. OS file
dialogs only appear to import a cover image or a secret file IN; the
resulting stego PNGs and revealed output stay inside the app's own
workspace/stego_images and workspace/revealed folders, listed right here
so the whole hide -> reveal round-trip never requires hunting through
the filesystem.

Two modes:
    Hide Data   -> pick a cover image (from workspace/originals) +
                   (text OR a file) + optional password -> produces a
                   lossless PNG saved into workspace/stego_images/.
    Reveal Data -> pick a stego PNG (from workspace/stego_images) +
                   optional password -> auto-detects whether the hidden
                   payload is text or a file; revealed files are saved
                   into workspace/revealed/.

All heavy lifting goes through core/steganography.py's *_async() helpers so
the UI thread never blocks on large images or files.
"""

import os
from tkinter import filedialog

import customtkinter as ctk

from core import steganography as steg
from core import workspace as ws
from desktop_ui.components.widgets import GlassCard, NeonButton, Toast, human_size, ShareWidget
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED


class StegoView(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        ws.ensure_workspace()
        self.mode = "hide"        # "hide" or "reveal"
        self.data_type = "text"   # "text" or "file" — only relevant in hide mode
        self.image_path: str | None = None
        self.secret_file_path: str | None = None

        self.secret_textbox = None
        self.secret_file_label = None
        self.output_box = None

        self._build_ui()
        self._rebuild_content_area()
        self._refresh_image_list()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            self, text="🖼️ Steganography", font=(FONT_FAMILY, 22, "bold"), text_color=COLORS["primary"],
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=PAD, pady=(PAD, 2))
        ctk.CTkLabel(
            self, text="Cover images and results stay in the app's workspace — "
                       "import once, then hide/reveal without leaving CipherMaster Pro.",
            font=(FONT_FAMILY, 11), text_color=COLORS["text_dim"],
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=PAD, pady=(0, PAD))

        # ---- LEFT: controls ----
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=2, column=0, sticky="nsew", padx=(PAD, 6), pady=(0, PAD))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(3, weight=1)

        top_card = GlassCard(left)
        top_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        top_card.grid_columnconfigure(0, weight=1)
        self.mode_switch = ctk.CTkSegmentedButton(
            top_card, values=["Hide Data", "Reveal Data"], command=self._on_mode_change,
            fg_color=COLORS["bg"], selected_color=COLORS["secondary"],
            selected_hover_color="#6D28D9", text_color=COLORS["text"],
        )
        self.mode_switch.set("Hide Data")
        self.mode_switch.grid(row=0, column=0, padx=PAD, pady=PAD, sticky="ew")

        sel_card = GlassCard(left)
        sel_card.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        sel_card.grid_columnconfigure(0, weight=1)
        self.image_label = ctk.CTkLabel(
            sel_card, text="No image selected — pick one from the list on the right.",
            text_color=COLORS["text_dim"], wraplength=320, justify="left",
        )
        self.image_label.grid(row=0, column=0, padx=PAD, pady=(PAD, 2), sticky="ew")
        self.capacity_label = ctk.CTkLabel(
            sel_card, text="", text_color=COLORS["text_dim"], font=(FONT_FAMILY, 11),
        )
        self.capacity_label.grid(row=1, column=0, padx=PAD, pady=(0, PAD), sticky="w")

        # ---- dynamic content area (rebuilt per mode/type) ----
        self.content_card = GlassCard(left)
        self.content_card.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        self.content_card.grid_columnconfigure(0, weight=1)

        pass_card = GlassCard(left)
        pass_card.grid(row=3, column=0, sticky="new", pady=(0, 10))
        pass_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(pass_card, text="Password (optional)", text_color=COLORS["text"]).grid(
            row=0, column=0, padx=PAD, pady=(PAD, 0), sticky="w"
        )
        self.password_entry = ctk.CTkEntry(
            pass_card, show="*", fg_color=COLORS["bg"], corner_radius=RADIUS_MED,
            placeholder_text="Leave empty for no encryption",
        )
        self.password_entry.grid(row=1, column=0, padx=PAD, pady=(4, PAD), sticky="ew")

        run_card = GlassCard(left)
        run_card.grid(row=4, column=0, sticky="ew")
        run_card.grid_columnconfigure(0, weight=1)
        self.run_btn = NeonButton(run_card, text="Run ▶", command=self._on_run)
        self.run_btn.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 8))
        self.status_label = ctk.CTkLabel(
            run_card, text="", text_color=COLORS["text_dim"], wraplength=320, justify="left",
        )
        self.status_label.grid(row=1, column=0, sticky="w", padx=PAD, pady=(0, PAD))

        # ---- Share bar — revealed after a successful run ----
        self.share_widget = ShareWidget(left, mode="text")   # starts as text; switches to file on demand
        self.share_widget.grid(row=5, column=0, sticky="ew", pady=(8, 0))
        self.share_widget.grid_remove()

        # ---- RIGHT: in-app workspace browser (images) ----
        right = ctk.CTkFrame(self, fg_color="transparent")
        right.grid(row=2, column=1, sticky="nsew", padx=(6, PAD), pady=(0, PAD))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)

        import_row = ctk.CTkFrame(right, fg_color="transparent")
        import_row.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ctk.CTkButton(
            import_row, text="📥 Import Image…", command=self._on_import_image,
            fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED,
        ).pack(side="left")

        self.image_list_frame = ctk.CTkScrollableFrame(
            right, fg_color=COLORS["surface"], corner_radius=20, label_text="",
        )
        self.image_list_frame.grid(row=1, column=0, sticky="nsew")
        self.image_list_frame.grid_columnconfigure(0, weight=1)

    # ------------------------------------------------------------------
    # DYNAMIC CONTENT AREA (hide: text/file toggle; reveal: output box)
    # ------------------------------------------------------------------
    def _rebuild_content_area(self) -> None:
        for w in self.content_card.winfo_children():
            w.destroy()
        self.secret_textbox = None
        self.secret_file_label = None
        self.output_box = None

        if self.mode == "hide":
            self.type_switch = ctk.CTkSegmentedButton(
                self.content_card, values=["Text", "File"], command=self._on_type_change,
                fg_color=COLORS["bg"], selected_color=COLORS["primary"],
                selected_hover_color="#00D9A8", text_color="#0B0F19",
            )
            self.type_switch.set("Text" if self.data_type == "text" else "File")
            self.type_switch.grid(row=0, column=0, padx=PAD, pady=(PAD, 8), sticky="ew")

            if self.data_type == "text":
                ctk.CTkLabel(self.content_card, text="Secret message", text_color=COLORS["text_dim"]).grid(
                    row=1, column=0, padx=PAD, pady=(0, 2), sticky="w"
                )
                self.secret_textbox = ctk.CTkTextbox(
                    self.content_card, height=110, corner_radius=RADIUS_MED,
                    fg_color=COLORS["bg"], text_color=COLORS["text"],
                )
                self.secret_textbox.grid(row=2, column=0, padx=PAD, pady=(0, PAD), sticky="nsew")
            else:
                self.secret_file_label = ctk.CTkLabel(
                    self.content_card, text="No file selected.", text_color=COLORS["text_dim"],
                    anchor="w", wraplength=280,
                )
                self.secret_file_label.grid(row=1, column=0, padx=PAD, pady=(0, 8), sticky="ew")
                ctk.CTkButton(
                    self.content_card, text="Import File to Hide…", command=self._on_import_secret_file,
                    fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED,
                ).grid(row=2, column=0, padx=PAD, pady=(0, PAD), sticky="w")
        else:  # reveal
            ctk.CTkLabel(self.content_card, text="Revealed output", text_color=COLORS["text_dim"]).grid(
                row=0, column=0, padx=PAD, pady=(PAD, 2), sticky="w"
            )
            self.output_box = ctk.CTkTextbox(
                self.content_card, height=130, corner_radius=RADIUS_MED,
                fg_color=COLORS["bg"], text_color=COLORS["primary"],
            )
            self.output_box.grid(row=1, column=0, padx=PAD, pady=(0, PAD), sticky="nsew")
            self.output_box.configure(state="disabled")

    def _on_mode_change(self, value: str) -> None:
        self.mode = "hide" if value == "Hide Data" else "reveal"
        self.image_path = None
        self.image_label.configure(text="No image selected — pick one from the list on the right.")
        self.capacity_label.configure(text="")
        self.status_label.configure(text="")
        self._rebuild_content_area()
        self._refresh_image_list()

    def _on_type_change(self, value: str) -> None:
        self.data_type = "text" if value == "Text" else "file"
        self._rebuild_content_area()

    # ------------------------------------------------------------------
    # WORKSPACE IMAGE LIST
    # ------------------------------------------------------------------
    def _categories_for_mode(self) -> list[str]:
        return ["originals", "stego_images"] if self.mode == "hide" else ["stego_images"]

    def _refresh_image_list(self) -> None:
        for w in self.image_list_frame.winfo_children():
            w.destroy()

        section_titles = {"originals": "📥 Originals", "stego_images": "🖼️ Stego Images"}
        image_exts = (".png", ".jpg", ".jpeg", ".bmp")
        any_rows = False

        for category in self._categories_for_mode():
            ok, files = ws.list_files(category)
            if not ok:
                continue
            images = [f for f in files if not f["is_dir"] and f["name"].lower().endswith(image_exts)]

            ctk.CTkLabel(
                self.image_list_frame, text=section_titles.get(category, category),
                font=(FONT_FAMILY, 12, "bold"), text_color=COLORS["text_dim"],
            ).pack(anchor="w", padx=10, pady=(10, 2))

            if not images:
                ctk.CTkLabel(
                    self.image_list_frame, text="  (empty)", text_color=COLORS["text_dim"], font=(FONT_FAMILY, 11),
                ).pack(anchor="w", padx=20, pady=(0, 6))
                continue

            for entry in images:
                any_rows = True
                self._build_image_row(entry, category)

        if not any_rows:
            ctk.CTkLabel(
                self.image_list_frame, text="No images yet — import a cover image to get started.",
                text_color=COLORS["text_dim"],
            ).pack(pady=30)

    def _build_image_row(self, entry: dict, category: str = "originals") -> None:
        is_selected = entry["path"] == self.image_path
        row = ctk.CTkFrame(
            self.image_list_frame, fg_color=COLORS["secondary"] if is_selected else COLORS["bg"],
            corner_radius=RADIUS_MED,
        )
        row.pack(fill="x", padx=10, pady=3)
        row.grid_columnconfigure(0, weight=1)

        label_text = f"🖼️ {entry['name']}  ·  {human_size(entry['size'])}"
        ctk.CTkButton(
            row, text=label_text, anchor="w", fg_color="transparent", hover_color=COLORS["surface"],
            text_color=COLORS["text"], command=lambda p=entry["path"]: self._on_select_image(p),
        ).grid(row=0, column=0, padx=4, pady=4, sticky="ew")

        # Share button for stego output images
        if category == "stego_images":
            ctk.CTkButton(
                row, text="📤", width=32, fg_color="transparent", hover_color="#7C3AED",
                text_color=COLORS["text"],
                command=lambda p=entry["path"]: self._share_stego_file_popup(p),
            ).grid(row=0, column=1, padx=2, pady=4)
            col_open, col_del = 2, 3
        else:
            col_open, col_del = 1, 2

        ctk.CTkButton(
            row, text="📂", width=32, fg_color="transparent", hover_color=COLORS["surface"],
            command=lambda p=entry["path"]: ws.reveal_in_os_file_manager(p),
        ).grid(row=0, column=col_open, padx=2, pady=4)
        ctk.CTkButton(
            row, text="🗑️", width=32, fg_color="transparent", hover_color=COLORS["error"],
            command=lambda p=entry["path"]: self._on_delete_image(p),
        ).grid(row=0, column=col_del, padx=(2, 6), pady=4)

    def _share_stego_file_popup(self, filepath: str) -> None:
        popup = ctk.CTkToplevel(self)
        popup.title(f"Share: {os.path.basename(filepath)}")
        popup.geometry("460x185")
        popup.configure(fg_color=COLORS["bg"])
        popup.transient(self.winfo_toplevel())
        popup.grab_set()
        popup.attributes("-topmost", True)

        card = GlassCard(popup)
        card.pack(fill="both", expand=True, padx=14, pady=14)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card, text=f"📤  {os.path.basename(filepath)}",
            font=(FONT_FAMILY, 13, "bold"), text_color=COLORS["primary"],
        ).grid(row=0, column=0, padx=14, pady=(14, 8), sticky="w")

        sw = ShareWidget(card, mode="file")
        sw.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 14))
        sw.set_file(filepath)

    def _on_select_image(self, path: str) -> None:
        self.image_path = path
        self.image_label.configure(text=f"Selected: {os.path.basename(path)}", text_color=COLORS["primary"])

        if self.mode == "hide":
            ok, cap = steg.get_capacity(path)
            if ok:
                self.capacity_label.configure(
                    text=f"Capacity: ~{cap['capacity_bytes']:,} bytes ({cap['width']}×{cap['height']}px)"
                )
            else:
                self.capacity_label.configure(text=f"⚠️ {cap}")
        else:
            self.capacity_label.configure(text="")
        self._refresh_image_list()

    def _on_delete_image(self, path: str) -> None:
        from tkinter import messagebox
        if not messagebox.askyesno("Remove from Workspace", f"Remove '{os.path.basename(path)}' from the app's workspace?"):
            return
        ok, res = ws.delete_file(path)
        if ok and self.image_path == path:
            self.image_path = None
            self.image_label.configure(text="No image selected — pick one from the list on the right.")
            self.capacity_label.configure(text="")
        Toast.show(self.winfo_toplevel(), "✅ Removed" if ok else f"❌ {res}", "success" if ok else "error")
        self._refresh_image_list()

    # ------------------------------------------------------------------
    # IMPORT (the OS dialogs left — bringing new files IN)
    # ------------------------------------------------------------------
    def _on_import_image(self) -> None:
        path = filedialog.askopenfilename(
            title="Select an image to import",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp"), ("All files", "*.*")],
        )
        if not path:
            return
        ok, res = ws.import_file(path, category="originals")
        if not ok:
            Toast.show(self.winfo_toplevel(), f"❌ {res}", "error")
            return
        Toast.show(self.winfo_toplevel(), f"✅ Imported {res['name']}", "success")
        self._refresh_image_list()

    def _on_import_secret_file(self) -> None:
        path = filedialog.askopenfilename(title="Select the file to hide")
        if not path:
            return
        ok, res = ws.import_file(path, category="originals")
        if not ok:
            Toast.show(self.winfo_toplevel(), f"❌ {res}", "error")
            return
        self.secret_file_path = res["path"]
        self.secret_file_label.configure(text=f"Selected: {res['name']}", text_color=COLORS["primary"])
        Toast.show(self.winfo_toplevel(), f"✅ Imported {res['name']}", "success")

    # ------------------------------------------------------------------
    # RUN
    # ------------------------------------------------------------------
    def _on_run(self) -> None:
        if not self.image_path:
            Toast.show(self.winfo_toplevel(), "⚠️ Select an image first.", "error")
            return

        password = self.password_entry.get().strip() or None

        if self.mode == "hide":
            self._run_hide(password)
        else:
            self._run_reveal(password)

    def _run_hide(self, password) -> None:
        default_name = os.path.splitext(os.path.basename(self.image_path))[0] + "_stego.png"
        out_path = ws.output_path("stego_images", default_name)

        if self.data_type == "text":
            text = self.secret_textbox.get("1.0", "end").rstrip("\n") if self.secret_textbox else ""
            if not text:
                Toast.show(self.winfo_toplevel(), "⚠️ Enter a secret message first.", "error")
                return
            self._start_run()
            steg.hide_text_async(
                self.image_path, text, out_path, password,
                on_complete=lambda ok, res: self.after(0, self._on_hide_done, ok, res),
            )
        else:
            if not self.secret_file_path:
                Toast.show(self.winfo_toplevel(), "⚠️ Import a file to hide first.", "error")
                return
            self._start_run()
            steg.hide_file_async(
                self.image_path, self.secret_file_path, out_path, password,
                on_complete=lambda ok, res: self.after(0, self._on_hide_done, ok, res),
            )

    def _run_reveal(self, password) -> None:
        out_dir = ws.get_category_dir("revealed")
        self._start_run()
        steg.reveal_auto_async(
            self.image_path, output_dir=out_dir, password=password,
            on_complete=lambda ok, res: self.after(0, self._on_reveal_done, ok, res),
        )

    def _start_run(self) -> None:
        self.run_btn.configure(state="disabled", text="Working…")
        self.status_label.configure(text="Processing…", text_color=COLORS["text_dim"])

    def _on_hide_done(self, ok: bool, result) -> None:
        self.run_btn.configure(state="normal", text="Run ▶")
        if ok:
            self.status_label.configure(
                text=f"✅ Saved to workspace: {os.path.basename(result['output_path'])} "
                     f"({result['bytes_hidden']} bytes hidden)",
                text_color=COLORS["primary"],
            )
            Toast.show(self.winfo_toplevel(), "✅ Hidden", "success")
            self._refresh_image_list()
            # Share the output stego image as a file
            out_path = result.get("output_path", "")
            if out_path and os.path.exists(out_path):
                self.share_widget._mode = "file"
                self.share_widget.set_file(out_path)
            else:
                self.share_widget.clear()
        else:
            self.status_label.configure(text=f"❌ {result}", text_color=COLORS["error"])
            Toast.show(self.winfo_toplevel(), "❌ Failed", "error")
            self.share_widget.clear()

    def _on_reveal_done(self, ok: bool, result) -> None:
        self.run_btn.configure(state="normal", text="Run ▶")
        if not ok:
            self.status_label.configure(text=f"❌ {result}", text_color=COLORS["error"])
            if self.output_box:
                self.output_box.configure(state="normal")
                self.output_box.delete("1.0", "end")
                self.output_box.configure(state="disabled")
            Toast.show(self.winfo_toplevel(), "❌ Failed", "error")
            self.share_widget.clear()
            return

        if self.output_box:
            self.output_box.configure(state="normal")
            self.output_box.delete("1.0", "end")
            if result["type"] == "text":
                self.output_box.insert("1.0", result["text"])
            else:
                self.output_box.insert("1.0", f"File saved to workspace:\n{os.path.basename(result['output_path'])}")
            self.output_box.configure(state="disabled")

        if result["type"] == "text":
            self.status_label.configure(text="✅ Text revealed below.", text_color=COLORS["primary"])
            # Share the revealed text
            self.share_widget._mode = "text"
            self.share_widget.set_text(result.get("text", ""))
        else:
            out_path = result.get("output_path", "")
            self.status_label.configure(
                text=f"✅ File revealed → {os.path.basename(out_path)}", text_color=COLORS["primary"],
            )
            # Share the revealed file
            self.share_widget._mode = "file"
            self.share_widget.set_file(out_path)

        Toast.show(self.winfo_toplevel(), "✅ Revealed", "success")
