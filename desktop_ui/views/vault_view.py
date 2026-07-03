"""
desktop_ui/views/vault_view.py
================================
The "Vault" screen — list/search/category/favorites/TOTP/auto-lock/
clipboard-clear logic. Setup/Unlock/Lock boilerplate lives in
LockedScreenBase; the Add/Edit/Duplicates/Settings dialogs live in
vault_dialogs.py. This file is the glue between them.

SECURITY NOTE ON PANIC MODE: _check_panic() overrides the base class hook
to test the entered password against the Panic Password BEFORE attempting
a normal unlock. If it matches, vault.panic_wipe() runs and the process
exits via os._exit(0) — NOT sys.exit() — because Tkinter can sometimes
swallow SystemExit raised inside a callback and keep the mainloop running,
which would defeat the entire point of an emergency wipe.
"""

import os

import customtkinter as ctk

from core.app_settings import AppSettings
from core.database import VaultManager
from core import totp as totp_lib
from desktop_ui.components.locked_screen_base import LockedScreenBase
from desktop_ui.components.widgets import GlassCard, NeonButton, Toast, ShareWidget
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED
from desktop_ui.views import vault_dialogs

AUTO_LOCK_SECONDS = 300  # 5 minutes of inactivity -> auto-lock
CLIPBOARD_CLEAR_SECONDS = 30
ALL_CATEGORIES = "All"


class VaultView(LockedScreenBase):
    screen_title = "Vault"
    screen_icon = "🔐"

    def __init__(self, master, **kwargs):
        self._clipboard_clear_job = None
        self._category_filter = ALL_CATEGORIES
        self._totp_refresh_job = None
        self._totp_labels = {}  # entry_id -> (CTkLabel, secret) for live refresh

        settings = AppSettings()
        saved_seconds = settings.get("auto_lock_seconds", AUTO_LOCK_SECONDS)
        self.AUTO_LOCK_SECONDS = saved_seconds if saved_seconds > 0 else float("inf")

        super().__init__(master, manager=VaultManager(), **kwargs)
        self.vault = self.manager  # alias kept for vault_dialogs.py and app.py's panic hotkey
        self._start_auto_lock_watcher()

    # ------------------------------------------------------------------
    # AUTO-LOCK TIMER
    # ------------------------------------------------------------------
    def _start_auto_lock_watcher(self) -> None:
        self.bind_all("<Button>", self._on_user_activity, add="+")
        self.bind_all("<Key>", self._on_user_activity, add="+")
        self._check_auto_lock()

    def _on_user_activity(self, _event=None) -> None:
        if self.vault.is_unlocked():
            self.vault.touch_activity()

    def _check_auto_lock(self) -> None:
        try:
            if self.vault.is_unlocked() and self.vault.seconds_since_activity() >= self.AUTO_LOCK_SECONDS:
                self.vault.lock()
                self._render()
                Toast.show(self.winfo_toplevel(), "🔒 Auto-locked after inactivity", "success")
        except Exception:
            pass  # the watcher must never crash the app
        self.after(5000, self._check_auto_lock)

    # ------------------------------------------------------------------
    # CLIPBOARD AUTO-CLEAR (used by vault_dialogs.py's password copy button)
    # ------------------------------------------------------------------
    def _copy_with_auto_clear(self, value: str) -> None:
        if self._clipboard_clear_job is not None:
            try:
                self.after_cancel(self._clipboard_clear_job)
            except Exception:
                pass

        self.clipboard_clear()
        self.clipboard_append(value)
        self._clipboard_clear_job = self.after(
            CLIPBOARD_CLEAR_SECONDS * 1000, lambda: self._clear_clipboard_if_unchanged(value)
        )
        Toast.show(self.winfo_toplevel(), f"📋 Copied (clears in {CLIPBOARD_CLEAR_SECONDS}s)", "success")

    def _clear_clipboard_if_unchanged(self, expected_value: str) -> None:
        try:
            current = self.clipboard_get()
        except Exception:
            current = None
        if current == expected_value:
            try:
                self.clipboard_clear()
            except Exception:
                pass
        self._clipboard_clear_job = None

    # ------------------------------------------------------------------
    # PANIC PASSWORD — overrides LockedScreenBase's hook, called from
    # _on_unlock() before any normal unlock attempt is made.
    # ------------------------------------------------------------------
    def _check_panic(self, candidate: str) -> bool:
        if self.vault.check_panic_password(candidate):
            self.vault.panic_wipe()
            os._exit(0)  # immediate, unstoppable process termination
        return False

    # ------------------------------------------------------------------
    # STATE 3: MAIN (unlocked)
    # ------------------------------------------------------------------
    def _render_main(self) -> None:
        if self._totp_refresh_job is not None:
            try:
                self.after_cancel(self._totp_refresh_job)
            except Exception:
                pass
            self._totp_refresh_job = None
        self._totp_labels.clear()

        # Sweep out any trashed entries past their retention window. Safe to
        # call every time the vault is unlocked — it's a no-op if there's
        # nothing old enough to purge.
        try:
            self.vault.auto_purge_old_trash(retention_days=30)
        except Exception:
            pass

        self.body.grid_rowconfigure(2, weight=1)

        # ---- row 0: search + category filter + add ----
        top_card = GlassCard(self.body)
        top_card.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(0, 8))
        top_card.grid_columnconfigure(0, weight=1)

        self.search_entry = ctk.CTkEntry(
            top_card, placeholder_text="Search services…", fg_color=COLORS["bg"], corner_radius=RADIUS_MED,
        )
        self.search_entry.grid(row=0, column=0, padx=(PAD, 8), pady=PAD, sticky="ew")
        self.search_entry.bind("<KeyRelease>", lambda e: self._refresh_list())

        ok, cats = self.vault.list_categories()
        cat_values = [ALL_CATEGORIES] + (cats if ok else [])
        self.category_menu = ctk.CTkOptionMenu(
            top_card, values=cat_values, command=self._on_category_change,
            fg_color=COLORS["bg"], button_color=COLORS["secondary"], button_hover_color="#6D28D9",
            corner_radius=RADIUS_MED, width=120,
        )
        self.category_menu.set(self._category_filter)
        self.category_menu.grid(row=0, column=1, padx=4, pady=PAD)

        NeonButton(top_card, text="+ Add", command=lambda: vault_dialogs.open_entry_dialog(self, None)).grid(
            row=0, column=2, padx=(4, PAD), pady=PAD
        )

        # ---- row 1: toolbar (lock, duplicates, csv, settings) ----
        tool_card = GlassCard(self.body)
        tool_card.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        tool_row = ctk.CTkFrame(tool_card, fg_color="transparent")
        tool_row.pack(fill="x", padx=8, pady=8)

        ctk.CTkButton(
            tool_row, text="🔒 Lock", command=self._on_lock, fg_color=COLORS["secondary"],
            hover_color="#6D28D9", corner_radius=RADIUS_MED, width=80,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            tool_row, text="🔁 Duplicates", command=lambda: vault_dialogs.open_duplicates_dialog(self),
            fg_color=COLORS["bg"], hover_color=COLORS["surface"], corner_radius=RADIUS_MED, width=110,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            tool_row, text="🔓 Weak Audit", command=lambda: vault_dialogs.open_weak_passwords_dialog(self),
            fg_color=COLORS["bg"], hover_color=COLORS["surface"], corner_radius=RADIUS_MED, width=110,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            tool_row, text="🗑️ Trash", command=lambda: vault_dialogs.open_trash_dialog(self),
            fg_color=COLORS["bg"], hover_color=COLORS["surface"], corner_radius=RADIUS_MED, width=90,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            tool_row, text="📥 Import CSV", command=lambda: vault_dialogs.import_csv(self),
            fg_color=COLORS["bg"], hover_color=COLORS["surface"], corner_radius=RADIUS_MED, width=110,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            tool_row, text="📤 Export CSV", command=lambda: vault_dialogs.export_csv(self),
            fg_color=COLORS["bg"], hover_color=COLORS["surface"], corner_radius=RADIUS_MED, width=110,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            tool_row, text="⚙️", width=40, command=lambda: vault_dialogs.open_vault_settings(self),
            fg_color=COLORS["bg"], hover_color=COLORS["surface"], corner_radius=RADIUS_MED,
        ).pack(side="right", padx=4)

        # ---- row 2: entry list ----
        self.list_frame = ctk.CTkScrollableFrame(
            self.body, fg_color=COLORS["surface"], corner_radius=20, label_text="",
        )
        self.list_frame.grid(row=2, column=0, sticky="nsew", padx=PAD, pady=(0, PAD))
        self.list_frame.grid_columnconfigure(0, weight=1)

        self._refresh_list()
        self._start_totp_refresh_loop()

    def _on_category_change(self, value: str) -> None:
        self._category_filter = value
        self._refresh_list()

    def _refresh_list(self) -> None:
        for w in self.list_frame.winfo_children():
            w.destroy()
        self._totp_labels.clear()

        query = self.search_entry.get().strip() if hasattr(self, "search_entry") else ""
        if query:
            ok, entries = self.vault.search_entries(query)
        elif self._category_filter and self._category_filter != ALL_CATEGORIES:
            ok, entries = self.vault.get_entries(category=self._category_filter)
        else:
            ok, entries = self.vault.get_entries()

        if not ok:
            ctk.CTkLabel(self.list_frame, text=str(entries), text_color=COLORS["error"]).pack(pady=20)
            return
        if not entries:
            ctk.CTkLabel(
                self.list_frame, text='No entries yet. Click "+ Add" to create one.', text_color=COLORS["text_dim"],
            ).pack(pady=20)
            return

        for entry in entries:
            row = ctk.CTkFrame(self.list_frame, fg_color=COLORS["bg"], corner_radius=RADIUS_MED)
            row.pack(fill="x", padx=10, pady=6)
            row.grid_columnconfigure(1, weight=1)

            star = "⭐" if entry.get("favorite") else "☆"
            ctk.CTkButton(
                row, text=star, width=30, fg_color="transparent", hover_color=COLORS["surface"],
                text_color=COLORS["primary"] if entry.get("favorite") else COLORS["text_dim"],
                command=lambda eid=entry["id"], fav=entry.get("favorite"): self._toggle_favorite(eid, not fav),
            ).grid(row=0, column=0, padx=(8, 0), pady=10)

            label_text = f"🔑 {entry['service']}"
            if entry.get("category"):
                label_text += f"   ·  {entry['category']}"
            ctk.CTkLabel(
                row, text=label_text, text_color=COLORS["text"], font=(FONT_FAMILY, 14, "bold"), anchor="w",
            ).grid(row=0, column=1, padx=8, pady=10, sticky="w")

            ok_full, full = self.vault.get_entry(entry["id"])
            if ok_full and full.get("totp_secret"):
                totp_label = ctk.CTkLabel(row, text="------", font=(FONT_FAMILY, 13, "bold"), text_color=COLORS["primary"])
                totp_label.grid(row=0, column=2, padx=(8, 2), pady=10)
                self._totp_labels[entry["id"]] = (totp_label, full["totp_secret"])
                ctk.CTkButton(
                    row, text="📋", width=30, fg_color="transparent", hover_color=COLORS["surface"],
                    text_color=COLORS["primary"],
                    command=lambda secret=full["totp_secret"]: self._copy_totp_code(secret),
                ).grid(row=0, column=3, padx=(0, 8), pady=10)

            ctk.CTkButton(
                row, text="View/Edit", width=90,
                command=lambda eid=entry["id"]: vault_dialogs.open_entry_dialog(self, eid),
                fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED,
            ).grid(row=0, column=4, padx=4, pady=10)
            ctk.CTkButton(
                row, text="📤", width=36,
                command=lambda eid=entry["id"], svc=entry["service"]: self._share_entry(eid, svc),
                fg_color="#7C3AED", hover_color="#6D28D9", corner_radius=RADIUS_MED,
            ).grid(row=0, column=5, padx=4, pady=10)
            ctk.CTkButton(
                row, text="Delete", width=70,
                command=lambda eid=entry["id"], svc=entry["service"]: self._on_delete(eid, svc),
                fg_color=COLORS["error"], hover_color="#C53030", corner_radius=RADIUS_MED,
            ).grid(row=0, column=6, padx=(4, 10), pady=10)

        self._update_totp_codes()

    def _toggle_favorite(self, entry_id: int, favorite: bool) -> None:
        ok, res = self.vault.set_favorite(entry_id, favorite)
        if ok:
            self._refresh_list()
        else:
            Toast.show(self.winfo_toplevel(), f"❌ {res}", "error")

    def _share_entry(self, entry_id: int, service_name: str) -> None:
        """Open a share popup for a vault entry (service + username + password)."""
        ok, entry = self.vault.get_entry(entry_id)
        if not ok:
            Toast.show(self.winfo_toplevel(), f"❌ {entry}", "error")
            return

        text = (
            f"Service:  {entry['service']}\n"
            f"Username: {entry['username']}\n"
            f"Password: {entry['password']}"
        )
        if entry.get("notes"):
            text += f"\nNotes:    {entry['notes']}"

        popup = ctk.CTkToplevel(self)
        popup.title(f"Share: {service_name}")
        popup.geometry("440x200")
        popup.configure(fg_color=COLORS["bg"])
        popup.transient(self.winfo_toplevel())
        popup.grab_set()
        popup.attributes("-topmost", True)

        from desktop_ui.components.widgets import GlassCard
        card = GlassCard(popup)
        card.pack(fill="both", expand=True, padx=14, pady=14)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(card, text=f"📤 Share — {service_name}",
                     font=(FONT_FAMILY, 14, "bold"), text_color=COLORS["primary"]).grid(
            row=0, column=0, padx=14, pady=(14, 8), sticky="w"
        )
        sw = ShareWidget(card, mode="text")
        sw.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 14))
        sw.set_text(text)

    # ------------------------------------------------------------------
    # TOTP LIVE CODE REFRESH
    # ------------------------------------------------------------------
    def _start_totp_refresh_loop(self) -> None:
        self._update_totp_codes()
        self._totp_refresh_job = self.after(1000, self._totp_tick)

    def _totp_tick(self) -> None:
        self._update_totp_codes()
        self._totp_refresh_job = self.after(1000, self._totp_tick)

    def _update_totp_codes(self) -> None:
        for entry_id, (label, secret) in list(self._totp_labels.items()):
            try:
                ok, res = totp_lib.generate_totp(secret)
                label.configure(text=f"{res['code']} ({res['seconds_remaining']}s)" if ok else "invalid")
            except Exception:
                pass  # a single broken TOTP entry must never crash the whole list

    def _copy_totp_code(self, secret: str) -> None:
        ok, res = totp_lib.generate_totp(secret)
        if ok:
            self._copy_with_auto_clear(res["code"])
        else:
            Toast.show(self.winfo_toplevel(), "❌ Invalid TOTP secret", "error")

    def _on_delete(self, entry_id: int, service_name: str) -> None:
        from tkinter import messagebox
        if not messagebox.askyesno(
            "Move to Trash",
            f"Move '{service_name}' to Trash? You can restore it from the 🗑️ Trash "
            f"button for 30 days before it's permanently deleted.",
        ):
            return
        ok, res = self.vault.delete_entry(entry_id)
        Toast.show(self.winfo_toplevel(), "🗑️ Moved to Trash" if ok else f"❌ {res}", "success" if ok else "error")
        self._refresh_list()
