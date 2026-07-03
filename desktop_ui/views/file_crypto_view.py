"""
desktop_ui/views/file_crypto_view.py
=====================================
The "File Encryptor" screen, rebuilt around the in-app Workspace
(core/workspace.py). The only time an OS file dialog appears is to bring a
brand-new file IN ("Import…") or to send a result back OUT ("Export…") —
every step in between (picking what to encrypt, picking what to decrypt,
where the output lands) happens entirely inside the app's own managed
folders, listed right here.

THREADING NOTE: core.file_crypto's *_async() helpers run the actual work on
a background thread so the UI never freezes on large files. Tkinter/
CustomTkinter widgets may only be touched from the main thread, so every
progress/completion callback here is marshaled back via `self.after(0, ...)`
before touching any widget.
"""

import os
from tkinter import filedialog

import customtkinter as ctk

# Optional drag-and-drop support (tkinterdnd2)
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _DND_AVAILABLE = True
except ImportError:
    _DND_AVAILABLE = False

from core import file_crypto as fc
from core import workspace as ws
from desktop_ui.components.widgets import GlassCard, NeonButton, Toast, human_size, ShareWidget
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED


class FileCryptoView(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        ws.ensure_workspace()
        self.mode = "Encrypt"  # "Encrypt" or "Decrypt"
        self.selected_path: str | None = None
        self._build_ui()
        self._refresh_lists()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            self, text="📁 File & Folder Encryptor", font=(FONT_FAMILY, 22, "bold"),
            text_color=COLORS["primary"],
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=PAD, pady=(PAD, 2))
        ctk.CTkLabel(
            self, text="Everything stays inside the app's workspace — import once, "
                       "then encrypt/decrypt without hunting for files on disk.",
            font=(FONT_FAMILY, 11), text_color=COLORS["text_dim"],
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=PAD, pady=(0, PAD))

        # ---- LEFT: action card (mode, selection, password, run) ----
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=2, column=0, sticky="nsew", padx=(PAD, 6), pady=(0, PAD))
        left.grid_columnconfigure(0, weight=1)

        top_card = GlassCard(left)
        top_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        top_card.grid_columnconfigure(0, weight=1)
        self.action_switch = ctk.CTkSegmentedButton(
            top_card, values=["Encrypt", "Decrypt"], command=self._on_mode_change,
            fg_color=COLORS["bg"], selected_color=COLORS["primary"],
            selected_hover_color="#00D9A8", text_color="#0B0F19",
        )
        self.action_switch.set("Encrypt")
        self.action_switch.grid(row=0, column=0, padx=PAD, pady=PAD, sticky="ew")

        sel_card = GlassCard(left)
        sel_card.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        sel_card.grid_columnconfigure(0, weight=1)
        self.selected_label = ctk.CTkLabel(
            sel_card, text="No file selected — pick one from the list on the right.",
            text_color=COLORS["text_dim"], wraplength=320, justify="left",
        )
        self.selected_label.grid(row=0, column=0, padx=PAD, pady=PAD, sticky="ew")

        # ── Drag-and-Drop zone ────────────────────────────────────────
        self._dnd_frame = ctk.CTkFrame(
            sel_card,
            fg_color=COLORS["bg"],
            corner_radius=RADIUS_MED,
            border_width=2,
            border_color=COLORS["secondary"],
        )
        self._dnd_frame.grid(row=1, column=0, padx=PAD, pady=(0, PAD), sticky="ew")
        self._dnd_frame.grid_columnconfigure(0, weight=1)

        self._dnd_label = ctk.CTkLabel(
            self._dnd_frame,
            text="📂  Drop a file or folder here",
            font=(FONT_FAMILY, 12),
            text_color=COLORS["text_dim"],
        )
        self._dnd_label.grid(row=0, column=0, pady=14)

        # Wire up DnD if available
        self._setup_drag_drop(self._dnd_frame)

        # Import button as fallback
        ctk.CTkButton(
            self._dnd_frame,
            text="Browse…", width=90,
            fg_color=COLORS["secondary"], hover_color="#6D28D9",
            text_color="#FFFFFF", corner_radius=RADIUS_MED,
            font=(FONT_FAMILY, 11),
            command=self._import_file,
        ).grid(row=1, column=0, pady=(0, 10))

        pass_card = GlassCard(left)
        pass_card.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        pass_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(pass_card, text="Password", text_color=COLORS["text"]).grid(
            row=0, column=0, padx=PAD, pady=(PAD, 0), sticky="w"
        )
        self.password_entry = ctk.CTkEntry(
            pass_card, show="*", fg_color=COLORS["bg"], corner_radius=RADIUS_MED,
            placeholder_text="Enter a strong password",
        )
        self.password_entry.grid(row=1, column=0, padx=PAD, pady=(4, PAD), sticky="ew")

        run_card = GlassCard(left)
        run_card.grid(row=3, column=0, sticky="ew")
        run_card.grid_columnconfigure(0, weight=1)
        self.run_btn = NeonButton(run_card, text="Run ▶", command=self._on_run)
        self.run_btn.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 8))
        self.progress_bar = ctk.CTkProgressBar(
            run_card, progress_color=COLORS["primary"], fg_color=COLORS["bg"], corner_radius=RADIUS_MED,
        )
        self.progress_bar.set(0)
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, 8))
        self.status_label = ctk.CTkLabel(
            run_card, text="", text_color=COLORS["text_dim"], wraplength=320, justify="left",
        )
        self.status_label.grid(row=2, column=0, sticky="w", padx=PAD, pady=(0, PAD))

        # ---- Share bar (file mode) — revealed after a successful run ----
        self.share_widget = ShareWidget(left, mode="file")
        self.share_widget.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        self.share_widget.grid_remove()

        # ---- RIGHT: in-app workspace browser ----
        right = ctk.CTkFrame(self, fg_color="transparent")
        right.grid(row=2, column=1, sticky="nsew", padx=(6, PAD), pady=(0, PAD))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)

        import_row = ctk.CTkFrame(right, fg_color="transparent")
        import_row.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ctk.CTkButton(
            import_row, text="📥 Import File…", command=lambda: self._on_import(folder=False),
            fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            import_row, text="📁 Import Folder…", command=lambda: self._on_import(folder=True),
            fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED,
        ).pack(side="left")

        self.list_frame = ctk.CTkScrollableFrame(
            right, fg_color=COLORS["surface"], corner_radius=20, label_text="",
        )
        self.list_frame.grid(row=1, column=0, sticky="nsew")
        self.list_frame.grid_columnconfigure(0, weight=1)

    # ------------------------------------------------------------------
    # WORKSPACE LISTS
    # ------------------------------------------------------------------
    def _categories_for_mode(self) -> list[str]:
        """Which workspace folders are relevant to show, per current mode."""
        return ["originals", "encrypted", "decrypted"] if self.mode == "Encrypt" else ["encrypted", "decrypted"]

    def _setup_drag_drop(self, widget) -> None:
        """Register DnD callbacks if tkinterdnd2 is installed."""
        if not _DND_AVAILABLE:
            return
        try:
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>",  self._on_drop)
            widget.dnd_bind("<<DragEnter>>", self._on_drag_enter)
            widget.dnd_bind("<<DragLeave>>", self._on_drag_leave)
        except Exception:
            pass

    def _on_drag_enter(self, event) -> None:
        try:
            self._dnd_frame.configure(border_color=COLORS["primary"])
            self._dnd_label.configure(
                text="🟢  Release to import",
                text_color=COLORS["primary"],
            )
        except Exception:
            pass

    def _on_drag_leave(self, event) -> None:
        try:
            self._dnd_frame.configure(border_color=COLORS["secondary"])
            self._dnd_label.configure(
                text="📂  Drop a file or folder here",
                text_color=COLORS["text_dim"],
            )
        except Exception:
            pass

    def _on_drop(self, event) -> None:
        """Handle a dropped file/folder path from the OS."""
        try:
            raw = event.data.strip()
            # tkinterdnd2 wraps paths with spaces in {braces}
            if raw.startswith("{") and raw.endswith("}"):
                raw = raw[1:-1]
            paths = raw.split("} {") if "} {" in raw else [raw]
            path = paths[0].strip()
            if not os.path.exists(path):
                Toast.show(self.winfo_toplevel(), "❌ File not found", "error")
                return
            self._import_path(path)
        except Exception as e:
            Toast.show(self.winfo_toplevel(), f"❌ Drop failed: {e}", "error")
        finally:
            self._on_drag_leave(None)

    def _import_file(self) -> None:
        """Browse dialog fallback for users without DnD."""
        path = filedialog.askopenfilename(title="Select file to import")
        if path:
            self._import_path(path)

    def _import_path(self, src_path: str) -> None:
        """Copy a file/folder into the workspace and select it."""
        import shutil
        try:
            dest_dir = ws.workspace_path("originals")
            os.makedirs(dest_dir, exist_ok=True)
            name = os.path.basename(src_path.rstrip("/\\"))
            dest = os.path.join(dest_dir, name)
            if os.path.isdir(src_path):
                if os.path.exists(dest):
                    shutil.rmtree(dest)
                shutil.copytree(src_path, dest)
            else:
                shutil.copy2(src_path, dest)
            self._refresh_lists()
            self.selected_path = dest
            self.selected_label.configure(
                text=f"✅  {name}", text_color=COLORS["primary"]
            )
            self._dnd_label.configure(
                text=f"✅  {name} imported", text_color=COLORS["primary"]
            )
            Toast.show(self.winfo_toplevel(), f"📂 Imported: {name}", "success")
        except Exception as e:
            Toast.show(self.winfo_toplevel(), f"❌ Import failed: {e}", "error")

    def _on_mode_change(self, value: str) -> None:
        self.mode = value
        self.selected_path = None
        self.selected_label.configure(text="No file selected — pick one from the list on the right.")
        self._refresh_lists()

    def _refresh_lists(self) -> None:
        for w in self.list_frame.winfo_children():
            w.destroy()

        section_titles = {
            "originals": "📥 Originals (ready to encrypt)",
            "encrypted": "🔒 Encrypted",
            "decrypted": "🔓 Decrypted",
        }

        any_rows = False
        for category in self._categories_for_mode():
            ok, files = ws.list_files(category)
            if not ok:
                continue

            ctk.CTkLabel(
                self.list_frame, text=section_titles.get(category, category),
                font=(FONT_FAMILY, 12, "bold"), text_color=COLORS["text_dim"],
            ).pack(anchor="w", padx=10, pady=(10, 2))

            # In Decrypt mode, only .cmpf files in "encrypted/" make sense to act on.
            visible = files
            if self.mode == "Decrypt" and category == "encrypted":
                visible = [f for f in files if f["name"].endswith(".cmpf")]

            if not visible:
                ctk.CTkLabel(
                    self.list_frame, text="  (empty)", text_color=COLORS["text_dim"], font=(FONT_FAMILY, 11),
                ).pack(anchor="w", padx=20, pady=(0, 6))
                continue

            for entry in visible:
                any_rows = True
                self._build_row(entry, category)

        if not any_rows:
            ctk.CTkLabel(
                self.list_frame, text="Nothing here yet — import a file to get started.",
                text_color=COLORS["text_dim"],
            ).pack(pady=30)

    def _build_row(self, entry: dict, category: str) -> None:
        is_selected = entry["path"] == self.selected_path
        row = ctk.CTkFrame(
            self.list_frame, fg_color=COLORS["secondary"] if is_selected else COLORS["bg"],
            corner_radius=RADIUS_MED,
        )
        row.pack(fill="x", padx=10, pady=3)
        row.grid_columnconfigure(0, weight=1)

        icon = "📁" if entry["is_dir"] else "📄"
        label_text = f"{icon} {entry['name']}  ·  {human_size(entry['size'])}"
        ctk.CTkButton(
            row, text=label_text, anchor="w", fg_color="transparent", hover_color=COLORS["surface"],
            text_color=COLORS["text"], command=lambda p=entry["path"]: self._on_select(p),
        ).grid(row=0, column=0, padx=4, pady=4, sticky="ew")

        # Share button — only for encrypted/decrypted outputs, not originals
        if category in ("encrypted", "decrypted"):
            ctk.CTkButton(
                row, text="📤", width=32, fg_color="transparent", hover_color="#7C3AED",
                text_color=COLORS["text"],
                command=lambda p=entry["path"]: self._share_file_popup(p),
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
            command=lambda p=entry["path"]: self._on_delete_workspace_file(p),
        ).grid(row=0, column=col_del, padx=(2, 6), pady=4)

    def _share_file_popup(self, filepath: str) -> None:
        """Open a small popup with file share options for the given path."""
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

    def _on_select(self, path: str) -> None:
        self.selected_path = path
        self.selected_label.configure(text=f"Selected: {os.path.basename(path)}", text_color=COLORS["primary"])
        self._refresh_lists()

    def _on_delete_workspace_file(self, path: str) -> None:
        from tkinter import messagebox
        if not messagebox.askyesno("Remove from Workspace", f"Remove '{os.path.basename(path)}' from the app's workspace?"):
            return
        ok, res = ws.delete_file(path)
        if ok and self.selected_path == path:
            self.selected_path = None
            self.selected_label.configure(text="No file selected — pick one from the list on the right.")
        Toast.show(self.winfo_toplevel(), "✅ Removed" if ok else f"❌ {res}", "success" if ok else "error")
        self._refresh_lists()

    # ------------------------------------------------------------------
    # IMPORT (the one OS dialog left — bringing a new file IN)
    # ------------------------------------------------------------------
    def _on_import(self, folder: bool) -> None:
        if folder:
            path = filedialog.askdirectory(title="Select a folder to import")
            if not path:
                return
            ok, res = ws.import_folder(path, category="originals")
        else:
            path = filedialog.askopenfilename(title="Select a file to import")
            if not path:
                return
            ok, res = ws.import_file(path, category="originals")

        if not ok:
            Toast.show(self.winfo_toplevel(), f"❌ {res}", "error")
            return
        Toast.show(self.winfo_toplevel(), f"✅ Imported {res['name']}", "success")
        self._refresh_lists()

    # ------------------------------------------------------------------
    # RUN
    # ------------------------------------------------------------------
    def _on_run(self) -> None:
        if not self.selected_path or not os.path.exists(self.selected_path):
            Toast.show(self.winfo_toplevel(), "⚠️ Select a file from the list first.", "error")
            return
        password = self.password_entry.get()
        if not password:
            Toast.show(self.winfo_toplevel(), "⚠️ Enter a password first.", "error")
            return

        is_dir = os.path.isdir(self.selected_path)
        on_progress = lambda done, total: self.after(0, self._update_progress, done, total)
        on_complete = lambda ok, result: self.after(0, self._on_finished, ok, result)

        self._start_run()

        if self.mode == "Encrypt":
            base_name = os.path.basename(self.selected_path.rstrip("/\\"))
            out_path = ws.output_path("encrypted", base_name + ".cmpf")
            if is_dir:
                fc.encrypt_folder_async(self.selected_path, out_path, password,
                                         on_complete=on_complete, on_progress=on_progress)
            else:
                fc.encrypt_file_async(self.selected_path, out_path, password,
                                       on_complete=on_complete, on_progress=on_progress)
        else:  # Decrypt
            out_dir = ws.get_category_dir("decrypted")
            # file_crypto.py auto-detects file-vs-folder archives from the .cmpf header itself.
            fc.decrypt_file_async(self.selected_path, out_dir, password,
                                   on_complete=lambda ok, res: self._on_decrypt_attempt(ok, res, out_dir, password),
                                   on_progress=on_progress)

    def _on_decrypt_attempt(self, ok: bool, result, out_dir: str, password: str) -> None:
        """decrypt_file() correctly refuses folder-archives; retry with decrypt_folder_async() in that case."""
        if not ok and isinstance(result, str) and "encrypted as a FOLDER" in result:
            fc.decrypt_folder_async(
                self.selected_path, out_dir, password,
                on_complete=lambda ok2, res2: self.after(0, self._on_finished, ok2, res2),
                on_progress=lambda d, t: self.after(0, self._update_progress, d, t),
            )
            return
        self.after(0, self._on_finished, ok, result)

    def _start_run(self) -> None:
        self.run_btn.configure(state="disabled", text="Working…")
        self.progress_bar.set(0)
        self.status_label.configure(text="Starting…", text_color=COLORS["text_dim"])

    def _update_progress(self, done: int, total: int) -> None:
        pct = (done / total) if total else 0
        self.progress_bar.set(pct)
        self.status_label.configure(text=f"{int(pct * 100)}%")

    def _on_finished(self, ok: bool, result) -> None:
        self.run_btn.configure(state="normal", text="Run ▶")
        if ok:
            self.progress_bar.set(1)
            out_path = result.get("output_path", "") if isinstance(result, dict) else ""
            self.status_label.configure(
                text=f"✅ Saved to workspace: {os.path.basename(out_path)}", text_color=COLORS["primary"],
            )
            Toast.show(self.winfo_toplevel(), "✅ Done", "success")
            self._refresh_lists()
            # Reveal share bar with the output file
            if out_path and os.path.exists(out_path):
                self.share_widget.set_file(out_path)
            else:
                self.share_widget.clear()
        else:
            self.progress_bar.set(0)
            self.status_label.configure(text=f"❌ {result}", text_color=COLORS["error"])
            Toast.show(self.winfo_toplevel(), "❌ Failed", "error")
            self.share_widget.clear()
