"""
desktop_ui/views/notes_view.py
================================
Encrypted Notes screen. Setup/Unlock/Lock boilerplate now lives in
LockedScreenBase (desktop_ui/components/locked_screen_base.py) — this file
only implements what's actually unique to Notes: the list + add/edit/delete
dialog.
"""
import customtkinter as ctk
from tkinter import messagebox

from core.notes import NotesManager
from desktop_ui.components.locked_screen_base import LockedScreenBase
from desktop_ui.components.widgets import GlassCard, NeonButton, Toast, ShareWidget
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED


class NotesView(LockedScreenBase):
    screen_title = "Notes"
    screen_icon = "📝"

    def __init__(self, master, **kwargs):
        super().__init__(master, manager=NotesManager(), **kwargs)

    # ---- main (unlocked) state ----
    def _render_main(self):
        self.body.grid_rowconfigure(1, weight=1)

        top = GlassCard(self.body)
        top.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        top.grid_columnconfigure(0, weight=1)
        self.search_entry = ctk.CTkEntry(top, placeholder_text="Search notes…",
                                          fg_color=COLORS["bg"], corner_radius=RADIUS_MED)
        self.search_entry.grid(row=0, column=0, padx=(PAD, 8), pady=PAD, sticky="ew")
        self.search_entry.bind("<KeyRelease>", lambda e: self._refresh_list())
        NeonButton(top, text="+ New", command=lambda: self._open_dialog(None)).grid(row=0, column=1, padx=4, pady=PAD)
        ctk.CTkButton(top, text="🔒 Lock", command=self._on_lock, fg_color=COLORS["secondary"],
                      hover_color="#6D28D9", corner_radius=RADIUS_MED).grid(row=0, column=2, padx=(4, PAD), pady=PAD)

        self.list_frame = ctk.CTkScrollableFrame(self.body, fg_color=COLORS["surface"], corner_radius=20, label_text="")
        self.list_frame.grid(row=1, column=0, sticky="nsew", padx=PAD, pady=(0, PAD))
        self.list_frame.grid_columnconfigure(0, weight=1)
        self._refresh_list()

    def _refresh_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        query = self.search_entry.get().strip() if hasattr(self, "search_entry") else ""
        ok, items = self.manager.search_notes(query) if query else self.manager.list_notes()
        if not ok or not items:
            ctk.CTkLabel(self.list_frame, text="No notes yet." if ok else str(items),
                         text_color=COLORS["text_dim"]).pack(pady=20)
            return
        for n in items:
            row = ctk.CTkFrame(self.list_frame, fg_color=COLORS["bg"], corner_radius=RADIUS_MED)
            row.pack(fill="x", padx=10, pady=6)
            row.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(row, text=f"📝 {n['title']}", text_color=COLORS["text"],
                         font=(FONT_FAMILY, 14, "bold")).grid(row=0, column=0, padx=14, pady=10, sticky="w")
            ctk.CTkButton(row, text="Open", width=70, command=lambda nid=n["id"]: self._open_dialog(nid),
                          fg_color=COLORS["secondary"], hover_color="#6D28D9",
                          corner_radius=RADIUS_MED).grid(row=0, column=1, padx=4, pady=10)
            ctk.CTkButton(row, text="📤 Share", width=80, command=lambda nid=n["id"]: self._share_note(nid),
                          fg_color="#7C3AED", hover_color="#6D28D9",
                          corner_radius=RADIUS_MED).grid(row=0, column=2, padx=4, pady=10)
            ctk.CTkButton(row, text="Delete", width=70, command=lambda nid=n["id"]: self._on_delete(nid),
                          fg_color=COLORS["error"], hover_color="#C53030",
                          corner_radius=RADIUS_MED).grid(row=0, column=3, padx=(4, 14), pady=10)

    def _on_delete(self, note_id):
        if not messagebox.askyesno("Delete Note", "Delete this note permanently?"):
            return
        ok, res = self.manager.delete_note(note_id)
        Toast.show(self.winfo_toplevel(), "✅ Deleted" if ok else f"❌ {res}", "success" if ok else "error")
        self._refresh_list()

    def _open_share_popup(self, title: str, body: str) -> None:
        popup = ctk.CTkToplevel(self)
        popup.title(f"Share: {title}")
        popup.geometry("420x200")
        popup.configure(fg_color=COLORS["bg"])
        popup.transient(self.winfo_toplevel())
        popup.grab_set()

        card = GlassCard(popup)
        card.pack(fill="both", expand=True, padx=14, pady=14)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(card, text=f"📤 Share — {title}",
                     font=(FONT_FAMILY, 14, "bold"), text_color=COLORS["primary"]).grid(
            row=0, column=0, padx=14, pady=(14, 8), sticky="w"
        )
        share = ShareWidget(card, mode="text")
        share.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 14))
        share.set_text(f"{title}\n\n{body}")

    def _share_note(self, note_id):
        """Open a share popup for a specific note's content."""
        ok, res = self.manager.get_note(note_id)
        if not ok:
            Toast.show(self.winfo_toplevel(), f"❌ {res}", "error")
            return

        popup = ctk.CTkToplevel(self)
        popup.title(f"Share: {res['title']}")
        popup.geometry("420x200")
        popup.configure(fg_color=COLORS["bg"])
        popup.transient(self.winfo_toplevel())
        popup.grab_set()

        card = GlassCard(popup)
        card.pack(fill="both", expand=True, padx=14, pady=14)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(card, text=f"📤 Share — {res['title']}",
                     font=(FONT_FAMILY, 14, "bold"), text_color=COLORS["primary"]).grid(
            row=0, column=0, padx=14, pady=(14, 8), sticky="w"
        )

        share = ShareWidget(card, mode="text")
        share.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 14))
        share.set_text(f"{res['title']}\n\n{res['body']}")

    def _open_dialog(self, note_id):
        existing = None
        if note_id is not None:
            ok, res = self.manager.get_note(note_id)
            if not ok:
                Toast.show(self.winfo_toplevel(), f"❌ {res}", "error")
                return
            existing = res

        dialog = ctk.CTkToplevel(self)
        dialog.title("Edit Note" if existing else "New Note")
        dialog.geometry("480x420")
        dialog.configure(fg_color=COLORS["bg"])
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()

        card = GlassCard(dialog)
        card.pack(fill="both", expand=True, padx=16, pady=16)
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, weight=1)

        title_entry = ctk.CTkEntry(card, placeholder_text="Title", fg_color=COLORS["bg"], corner_radius=RADIUS_MED)
        title_entry.insert(0, existing["title"] if existing else "")
        title_entry.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="ew")

        body_box = ctk.CTkTextbox(card, fg_color=COLORS["bg"], corner_radius=RADIUS_MED, text_color=COLORS["text"])
        if existing:
            body_box.insert("1.0", existing["body"])
        body_box.grid(row=2, column=0, padx=16, pady=8, sticky="nsew")

        status_label = ctk.CTkLabel(card, text="", text_color=COLORS["error"])
        status_label.grid(row=3, column=0, padx=16, pady=(0, 4))

        def on_save():
            title = title_entry.get().strip()
            body = body_box.get("1.0", "end").rstrip("\n")
            if not title:
                status_label.configure(text="Title is required.")
                return
            if existing:
                ok, res = self.manager.update_note(existing["id"], title, body)
            else:
                ok, res = self.manager.add_note(title, body)
            if not ok:
                status_label.configure(text=str(res))
                return
            Toast.show(self.winfo_toplevel(), "✅ Saved", "success")
            dialog.destroy()
            self._refresh_list()

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.grid(row=4, column=0, padx=16, pady=(8, 16), sticky="ew")
        btn_row.grid_columnconfigure(0, weight=1)
        NeonButton(btn_row, text="Save", command=on_save).grid(row=0, column=0, sticky="ew", padx=(0, 6))

        def on_share():
            body_text = body_box.get("1.0", "end").rstrip("\n")
            title_text = title_entry.get().strip() or "Note"
            self._open_share_popup(title_text, body_text)

        ctk.CTkButton(
            btn_row, text="📤 Share", command=on_share,
            fg_color="#7C3AED", hover_color="#6D28D9", corner_radius=RADIUS_MED,
            font=(FONT_FAMILY, 14, "bold"),
        ).grid(row=0, column=1, sticky="ew", padx=(6, 0))
