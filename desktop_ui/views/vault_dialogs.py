"""
desktop_ui/views/vault_dialogs.py
====================================
Dialog builders for the Vault screen, split out of vault_view.py to keep
that file focused on the list/search/toolbar logic. Every function here
takes `view` (the VaultView instance) as its first argument and operates
on view.vault, view.winfo_toplevel(), view._refresh_list(), and
view._copy_with_auto_clear() — there's no separate state, these are just
grouped builders for CTkToplevel dialogs.
"""

from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import totp as totp_lib
from core.csv_io import export_entries_to_csv, import_entries_from_csv
from core.database import VaultManager
from core.vault_backup import export_vault, restore_vault
from core.vault_pdf_export import export_entries_to_pdf
from desktop_ui.components.widgets import DangerButton, GlassCard, NeonButton, Toast, ShareWidget
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED


# ──────────────────────────────────────────────────────────────────────────
# ADD / EDIT ENTRY
# ──────────────────────────────────────────────────────────────────────────

def open_entry_dialog(view, entry_id) -> None:
    existing = None
    if entry_id is not None:
        ok, res = view.vault.get_entry(entry_id)
        if not ok:
            Toast.show(view.winfo_toplevel(), f"❌ {res}", "error")
            return
        existing = res

    dialog = ctk.CTkToplevel(view)
    dialog.title("Edit Entry" if existing else "Add Entry")
    dialog.geometry("460x620")
    dialog.configure(fg_color=COLORS["bg"])
    dialog.transient(view.winfo_toplevel())
    dialog.grab_set()

    scroll = ctk.CTkScrollableFrame(dialog, fg_color="transparent", label_text="")
    scroll.pack(fill="both", expand=True, padx=10, pady=10)

    card = GlassCard(scroll)
    card.pack(fill="x")
    card.grid_columnconfigure(1, weight=1)

    def labeled_entry(row, label, show=None, initial=""):
        ctk.CTkLabel(card, text=label, text_color=COLORS["text"]).grid(
            row=row, column=0, padx=(16, 8), pady=10, sticky="w"
        )
        e = ctk.CTkEntry(card, show=show, fg_color=COLORS["bg"], corner_radius=RADIUS_MED)
        e.insert(0, initial)
        e.grid(row=row, column=1, padx=(0, 16), pady=10, sticky="ew")
        return e

    service_entry = labeled_entry(0, "Service", initial=existing["service"] if existing else "")
    username_entry = labeled_entry(1, "Username", initial=existing["username"] if existing else "")

    ctk.CTkLabel(card, text="Password", text_color=COLORS["text"]).grid(
        row=2, column=0, padx=(16, 8), pady=10, sticky="w"
    )
    pw_row = ctk.CTkFrame(card, fg_color="transparent")
    pw_row.grid(row=2, column=1, padx=(0, 16), pady=10, sticky="ew")
    pw_row.grid_columnconfigure(0, weight=1)
    password_entry = ctk.CTkEntry(pw_row, show="*", fg_color=COLORS["bg"], corner_radius=RADIUS_MED)
    password_entry.insert(0, existing["password"] if existing else "")
    password_entry.grid(row=0, column=0, sticky="ew")
    ctk.CTkButton(
        pw_row, text="📋", width=36, corner_radius=RADIUS_MED,
        fg_color=COLORS["secondary"], hover_color="#6D28D9",
        command=lambda: view._copy_with_auto_clear(password_entry.get()),
    ).grid(row=0, column=1, padx=(6, 0))

    ctk.CTkLabel(card, text="Category", text_color=COLORS["text"]).grid(
        row=3, column=0, padx=(16, 8), pady=10, sticky="w"
    )
    category_entry = ctk.CTkEntry(
        card, fg_color=COLORS["bg"], corner_radius=RADIUS_MED, placeholder_text="e.g. Email, Work, Banking",
    )
    category_entry.insert(0, existing.get("category", "") if existing else "")
    category_entry.grid(row=3, column=1, padx=(0, 16), pady=10, sticky="ew")

    favorite_var = ctk.BooleanVar(value=existing.get("favorite", False) if existing else False)
    ctk.CTkCheckBox(
        card, text="⭐ Favorite", variable=favorite_var, text_color=COLORS["text"],
        fg_color=COLORS["primary"], checkmark_color="#0B0F19",
    ).grid(row=4, column=1, padx=(0, 16), pady=(0, 10), sticky="w")

    ctk.CTkLabel(card, text="2FA Secret", text_color=COLORS["text"]).grid(
        row=5, column=0, padx=(16, 8), pady=10, sticky="w"
    )
    totp_row = ctk.CTkFrame(card, fg_color="transparent")
    totp_row.grid(row=5, column=1, padx=(0, 16), pady=10, sticky="ew")
    totp_row.grid_columnconfigure(0, weight=1)
    totp_entry = ctk.CTkEntry(
        totp_row, fg_color=COLORS["bg"], corner_radius=RADIUS_MED, placeholder_text="Base32 TOTP secret (optional)",
    )
    totp_entry.insert(0, existing.get("totp_secret", "") if existing else "")
    totp_entry.grid(row=0, column=0, sticky="ew")
    ctk.CTkButton(
        totp_row, text="🎲", width=36, corner_radius=RADIUS_MED,
        fg_color=COLORS["secondary"], hover_color="#6D28D9",
        command=lambda: _fill_random_totp(totp_entry),
    ).grid(row=0, column=1, padx=(6, 0))

    totp_preview = ctk.CTkLabel(card, text="", text_color=COLORS["primary"], font=(FONT_FAMILY, 12, "bold"))
    totp_preview.grid(row=6, column=1, padx=(0, 16), pady=(0, 10), sticky="w")

    def refresh_totp_preview():
        if not dialog.winfo_exists():
            return
        secret = totp_entry.get().strip()
        if secret:
            ok, res = totp_lib.generate_totp(secret)
            totp_preview.configure(text=f"Preview: {res['code']}" if ok else "Invalid secret")
        else:
            totp_preview.configure(text="")
        dialog.after(1000, refresh_totp_preview)

    refresh_totp_preview()

    ctk.CTkLabel(card, text="Notes", text_color=COLORS["text"]).grid(
        row=7, column=0, padx=(16, 8), pady=10, sticky="nw"
    )
    notes_box = ctk.CTkTextbox(card, height=80, fg_color=COLORS["bg"], corner_radius=RADIUS_MED)
    notes_box.grid(row=7, column=1, padx=(0, 16), pady=10, sticky="ew")
    if existing and existing.get("notes"):
        notes_box.insert("1.0", existing["notes"])

    status_label = ctk.CTkLabel(card, text="", text_color=COLORS["error"], wraplength=380)
    status_label.grid(row=8, column=0, columnspan=2, padx=16, pady=(0, 4))

    def on_save():
        service = service_entry.get().strip()
        username = username_entry.get().strip()
        password = password_entry.get()
        category = category_entry.get().strip()
        favorite = favorite_var.get()
        totp_secret = totp_entry.get().strip()
        notes = notes_box.get("1.0", "end").rstrip("\n")
        if not service:
            status_label.configure(text="Service name is required.")
            return

        if totp_secret:
            ok_check, _ = totp_lib.generate_totp(totp_secret)
            if not ok_check:
                status_label.configure(text="2FA secret is not valid base32 — leave empty if unsure.")
                return

        if existing:
            ok, res = view.vault.update_entry(
                existing["id"], service, username, password, notes,
                category=category, favorite=favorite, totp_secret=totp_secret,
            )
        else:
            ok, res = view.vault.add_entry(
                service, username, password, notes,
                category=category, favorite=favorite, totp_secret=totp_secret,
            )

        if not ok:
            status_label.configure(text=str(res))
            return

        Toast.show(view.winfo_toplevel(), "✅ Saved", "success")
        dialog.destroy()
        view._refresh_list()

    action_row = ctk.CTkFrame(card, fg_color="transparent")
    action_row.grid(row=9, column=0, columnspan=2, padx=16, pady=(8, 16), sticky="ew")
    action_row.grid_columnconfigure(0, weight=1)
    NeonButton(action_row, text="Save", command=on_save).grid(row=0, column=0, sticky="ew", padx=(0, 6))

    def on_share_entry():
        svc  = service_entry.get().strip() or "Entry"
        user = username_entry.get().strip()
        pw   = password_entry.get()
        text = f"Service: {svc}\nUsername: {user}\nPassword: {pw}"
        _open_text_share_popup(dialog, svc, text)

    ctk.CTkButton(
        action_row, text="📤 Share", command=on_share_entry,
        fg_color="#7C3AED", hover_color="#6D28D9", corner_radius=RADIUS_MED,
        font=(FONT_FAMILY, 14, "bold"),
    ).grid(row=0, column=1, sticky="ew", padx=(6, 0))


def _open_text_share_popup(parent_widget, title: str, text: str) -> None:
    """Generic share popup for text content (used by vault entries and notes)."""
    import customtkinter as ctk
    popup = ctk.CTkToplevel(parent_widget)
    popup.title(f"Share: {title}")
    popup.geometry("440x200")
    popup.configure(fg_color=COLORS["bg"])
    try:
        popup.transient(parent_widget.winfo_toplevel())
    except Exception:
        pass
    popup.grab_set()
    popup.attributes("-topmost", True)

    card = GlassCard(popup)
    card.pack(fill="both", expand=True, padx=14, pady=14)
    card.grid_columnconfigure(0, weight=1)

    ctk.CTkLabel(card, text=f"📤 Share — {title}",
                 font=(FONT_FAMILY, 14, "bold"), text_color=COLORS["primary"]).grid(
        row=0, column=0, padx=14, pady=(14, 8), sticky="w"
    )
    share = ShareWidget(card, mode="text")
    share.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 14))
    share.set_text(text)


def _fill_random_totp(entry_widget: ctk.CTkEntry) -> None:
    secret = totp_lib.generate_secret()
    entry_widget.delete(0, "end")
    entry_widget.insert(0, secret)


# ──────────────────────────────────────────────────────────────────────────
# DUPLICATE PASSWORD DETECTOR
# ──────────────────────────────────────────────────────────────────────────

def open_duplicates_dialog(view) -> None:
    ok, res = view.vault.find_duplicate_passwords()
    if not ok:
        Toast.show(view.winfo_toplevel(), f"❌ {res}", "error")
        return

    dialog = ctk.CTkToplevel(view)
    dialog.title("Duplicate Passwords")
    dialog.geometry("420x480")
    dialog.configure(fg_color=COLORS["bg"])
    dialog.transient(view.winfo_toplevel())
    dialog.grab_set()

    scroll = ctk.CTkScrollableFrame(dialog, fg_color="transparent", label_text="")
    scroll.pack(fill="both", expand=True, padx=10, pady=10)

    groups = res["duplicate_groups"]
    if not groups:
        card = GlassCard(scroll)
        card.pack(fill="x", pady=10)
        ctk.CTkLabel(
            card, text="✅ No duplicate passwords found!", text_color=COLORS["primary"],
            font=(FONT_FAMILY, 14, "bold"),
        ).pack(padx=20, pady=30)
        return

    ctk.CTkLabel(
        scroll, text=f"⚠️ {res['total_duplicate_entries']} entries share a password across "
                     f"{len(groups)} group(s):",
        text_color=COLORS["error"], font=(FONT_FAMILY, 13, "bold"), wraplength=380, justify="left",
    ).pack(anchor="w", pady=(0, 10))

    for group in groups:
        card = GlassCard(scroll, border_color=COLORS["error"])
        card.pack(fill="x", pady=6)
        services = ", ".join(m["service"] for m in group)
        ctk.CTkLabel(
            card, text=f"🔁 {services}", text_color=COLORS["text"], wraplength=360, justify="left",
        ).pack(padx=16, pady=12, anchor="w")


# ──────────────────────────────────────────────────────────────────────────
# CSV IMPORT / EXPORT
# ──────────────────────────────────────────────────────────────────────────

def open_trash_dialog(view) -> None:
    dialog = ctk.CTkToplevel(view)
    dialog.title("Trash")
    dialog.geometry("440x520")
    dialog.configure(fg_color=COLORS["bg"])
    dialog.transient(view.winfo_toplevel())
    dialog.grab_set()

    header = ctk.CTkFrame(dialog, fg_color="transparent")
    header.pack(fill="x", padx=16, pady=(16, 0))
    ctk.CTkLabel(
        header, text="🗑️ Trash", font=(FONT_FAMILY, 16, "bold"), text_color=COLORS["primary"],
    ).pack(side="left")

    def on_empty_all():
        if not messagebox.askyesno(
            "Empty Trash",
            "Permanently delete EVERY entry in Trash? This cannot be undone.",
        ):
            return
        ok, res = view.vault.empty_trash()
        Toast.show(view.winfo_toplevel(), f"✅ Purged {res['purged_count']} entries" if ok else f"❌ {res}",
                   "success" if ok else "error")
        dialog.destroy()
        open_trash_dialog(view)  # reopen fresh (now empty)

    ctk.CTkButton(
        header, text="Empty Trash", command=on_empty_all, width=110,
        fg_color=COLORS["error"], hover_color="#C53030", corner_radius=RADIUS_MED,
    ).pack(side="right")

    scroll = ctk.CTkScrollableFrame(dialog, fg_color="transparent", label_text="")
    scroll.pack(fill="both", expand=True, padx=10, pady=10)

    ok, trash = view.vault.list_trash()
    if not ok:
        ctk.CTkLabel(scroll, text=str(trash), text_color=COLORS["error"]).pack(pady=20)
        return
    if not trash:
        card = GlassCard(scroll)
        card.pack(fill="x", pady=10)
        ctk.CTkLabel(
            card, text="🗑️ Trash is empty.", text_color=COLORS["text_dim"], font=(FONT_FAMILY, 13),
        ).pack(padx=20, pady=30)
        return

    ctk.CTkLabel(
        scroll, text="Entries are permanently deleted automatically after 30 days.",
        text_color=COLORS["text_dim"], font=(FONT_FAMILY, 11), wraplength=380, justify="left",
    ).pack(anchor="w", pady=(0, 10))

    def on_restore(entry_id):
        ok, res = view.vault.restore_entry(entry_id)
        Toast.show(view.winfo_toplevel(), "✅ Restored" if ok else f"❌ {res}", "success" if ok else "error")
        dialog.destroy()
        open_trash_dialog(view)
        view._refresh_list()

    def on_purge(entry_id, service):
        if not messagebox.askyesno("Delete Forever", f"Permanently delete '{service}'? This cannot be undone."):
            return
        ok, res = view.vault.purge_entry(entry_id)
        Toast.show(view.winfo_toplevel(), "✅ Permanently deleted" if ok else f"❌ {res}",
                   "success" if ok else "error")
        dialog.destroy()
        open_trash_dialog(view)

    for item in trash:
        card = GlassCard(scroll)
        card.pack(fill="x", pady=6)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card, text=f"🔑 {item['service']}", text_color=COLORS["text"], font=(FONT_FAMILY, 13, "bold"),
        ).grid(row=0, column=0, padx=16, pady=(12, 0), sticky="w")
        ctk.CTkLabel(
            card, text=f"Deleted {item['deleted_at'][:19].replace('T', ' ')}",
            text_color=COLORS["text_dim"], font=(FONT_FAMILY, 10),
        ).grid(row=1, column=0, padx=16, pady=(0, 10), sticky="w")

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.grid(row=0, column=1, rowspan=2, padx=12, pady=10)
        ctk.CTkButton(
            btn_row, text="♻️ Restore", width=90, command=lambda eid=item["id"]: on_restore(eid),
            fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btn_row, text="Delete Forever", width=110,
            command=lambda eid=item["id"], svc=item["service"]: on_purge(eid, svc),
            fg_color=COLORS["error"], hover_color="#C53030", corner_radius=RADIUS_MED,
        ).pack(side="left")


def open_weak_passwords_dialog(view) -> None:
    ok, res = view.vault.find_weak_passwords()
    if not ok:
        Toast.show(view.winfo_toplevel(), f"❌ {res}", "error")
        return

    dialog = ctk.CTkToplevel(view)
    dialog.title("Weak Passwords")
    dialog.geometry("420x480")
    dialog.configure(fg_color=COLORS["bg"])
    dialog.transient(view.winfo_toplevel())
    dialog.grab_set()

    scroll = ctk.CTkScrollableFrame(dialog, fg_color="transparent", label_text="")
    scroll.pack(fill="both", expand=True, padx=10, pady=10)

    weak = res["weak_entries"]
    if not weak:
        card = GlassCard(scroll)
        card.pack(fill="x", pady=10)
        ctk.CTkLabel(
            card, text="✅ No weak passwords found!", text_color=COLORS["primary"],
            font=(FONT_FAMILY, 14, "bold"),
        ).pack(padx=20, pady=30)
        return

    ctk.CTkLabel(
        scroll, text=f"⚠️ {len(weak)} password(s) score below 'Strong' (60+ bits of entropy):",
        text_color=COLORS["error"], font=(FONT_FAMILY, 13, "bold"), wraplength=380, justify="left",
    ).pack(anchor="w", pady=(0, 10))

    strength_colors = {
        "Very Weak": COLORS["error"], "Weak": "#F97316", "Fair": "#EAB308",
        "Strong": "#22C55E", "Very Strong": COLORS["primary"],
    }
    for entry in weak:
        card = GlassCard(scroll, border_color=strength_colors.get(entry["strength"], COLORS["error"]))
        card.pack(fill="x", pady=6)
        ctk.CTkLabel(
            card, text=f"🔓 {entry['service']}", text_color=COLORS["text"],
            font=(FONT_FAMILY, 13, "bold"),
        ).pack(padx=16, pady=(12, 2), anchor="w")
        ctk.CTkLabel(
            card, text=f"{entry['strength']} — {entry['bits']} bits",
            text_color=strength_colors.get(entry["strength"], COLORS["error"]),
            font=(FONT_FAMILY, 11),
        ).pack(padx=16, pady=(0, 12), anchor="w")



    ok, entries = view.vault.get_entries()
    if not ok or not entries:
        Toast.show(view.winfo_toplevel(), "⚠️ No entries to export.", "error")
        return

    if not messagebox.askyesno(
        "Export to CSV — Security Warning",
        "CSV files are PLAINTEXT — anyone who opens this file can read every "
        "password. Make sure to store/delete it securely. Continue?",
    ):
        return

    full_entries = []
    for e in entries:
        ok2, full = view.vault.get_entry(e["id"])
        if ok2:
            full_entries.append(full)

    out_path = filedialog.asksaveasfilename(
        title="Save vault CSV as", defaultextension=".csv",
        initialfile="vault_export.csv", filetypes=[("CSV file", "*.csv")],
    )
    if not out_path:
        return

    ok3, res = export_entries_to_csv(full_entries, out_path)
    Toast.show(
        view.winfo_toplevel(),
        f"✅ Exported {res['count']} entries" if ok3 else f"❌ {res}",
        "success" if ok3 else "error",
    )


def import_csv(view) -> None:
    in_path = filedialog.askopenfilename(title="Select CSV to import", filetypes=[("CSV file", "*.csv")])
    if not in_path:
        return

    ok, res = import_entries_from_csv(in_path)
    if not ok:
        Toast.show(view.winfo_toplevel(), f"❌ {res}", "error")
        return

    entries = res["entries"]
    if not entries:
        Toast.show(view.winfo_toplevel(), "⚠️ No valid entries found in that CSV.", "error")
        return

    if not messagebox.askyesno(
        "Import CSV",
        f"Found {len(entries)} entries (skipped {res['skipped']} invalid rows). "
        f"Add them all to your vault now?",
    ):
        return

    added, failed = 0, 0
    for e in entries:
        ok2, _ = view.vault.add_entry(e["service"], e["username"], e["password"], e.get("notes", ""))
        if ok2:
            added += 1
        else:
            failed += 1

    Toast.show(
        view.winfo_toplevel(),
        f"✅ Imported {added} entries" + (f" ({failed} failed)" if failed else ""),
        "success",
    )
    view._refresh_list()


# ──────────────────────────────────────────────────────────────────────────
# VAULT SETTINGS (panic password, backup/restore, PDF export, danger zone)
# ──────────────────────────────────────────────────────────────────────────

def open_vault_settings(view) -> None:
    dialog = ctk.CTkToplevel(view)
    dialog.title("Vault Settings")
    dialog.geometry("420x680")
    dialog.configure(fg_color=COLORS["bg"])
    dialog.transient(view.winfo_toplevel())
    dialog.grab_set()

    scroll = ctk.CTkScrollableFrame(dialog, fg_color="transparent", label_text="")
    scroll.pack(fill="both", expand=True, padx=10, pady=10)
    scroll.grid_columnconfigure(0, weight=1)

    _build_panic_section(view, scroll)
    _build_backup_section(view, dialog, scroll)
    _build_pdf_section(view, scroll)
    _build_danger_section(view, dialog, scroll)


def _build_panic_section(view, scroll) -> None:
    panic_card = GlassCard(scroll)
    panic_card.grid(row=0, column=0, sticky="ew", pady=(0, 12))
    panic_card.grid_columnconfigure(0, weight=1)

    ctk.CTkLabel(
        panic_card, text="🚨 Panic Password", font=(FONT_FAMILY, 15, "bold"), text_color=COLORS["error"],
    ).grid(row=0, column=0, padx=20, pady=(20, 4), sticky="w")
    ctk.CTkLabel(
        panic_card,
        text="If entered at the lock screen instead of your\n"
             "master password, this PERMANENTLY destroys\n"
             "the entire vault — no confirmation, no undo.",
        text_color=COLORS["text_dim"], justify="left",
    ).grid(row=1, column=0, padx=20, pady=(0, 10), sticky="w")

    panic_entry = ctk.CTkEntry(
        panic_card, show="*", placeholder_text="New panic password",
        fg_color=COLORS["bg"], corner_radius=RADIUS_MED,
    )
    panic_entry.grid(row=2, column=0, padx=20, pady=6, sticky="ew")

    panic_status = ctk.CTkLabel(panic_card, text="", text_color=COLORS["error"], wraplength=340)
    panic_status.grid(row=3, column=0, padx=20, pady=(0, 6), sticky="w")

    def on_set_panic():
        ok, res = view.vault.set_panic_password(panic_entry.get())
        panic_status.configure(text=str(res), text_color=COLORS["primary"] if ok else COLORS["error"])
        if ok:
            Toast.show(view.winfo_toplevel(), "✅ Panic password set", "success")

    ctk.CTkButton(
        panic_card, text="Set Panic Password", command=on_set_panic,
        fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED,
    ).grid(row=4, column=0, padx=20, pady=(0, 20), sticky="ew")


def _build_backup_section(view, dialog, scroll) -> None:
    backup_card = GlassCard(scroll)
    backup_card.grid(row=1, column=0, sticky="ew", pady=(0, 12))
    backup_card.grid_columnconfigure(0, weight=1)

    ctk.CTkLabel(
        backup_card, text="💾 Backup & Restore", font=(FONT_FAMILY, 15, "bold"), text_color=COLORS["primary"],
    ).grid(row=0, column=0, padx=20, pady=(20, 4), sticky="w")
    ctk.CTkLabel(
        backup_card,
        text="Exports the encrypted vault file, wrapped in a\n"
             "second layer of encryption with a backup password.\n"
             "Restoring still requires your master password.",
        text_color=COLORS["text_dim"], justify="left",
    ).grid(row=1, column=0, padx=20, pady=(0, 10), sticky="w")

    backup_pw_entry = ctk.CTkEntry(
        backup_card, show="*", placeholder_text="Backup password",
        fg_color=COLORS["bg"], corner_radius=RADIUS_MED,
    )
    backup_pw_entry.grid(row=2, column=0, padx=20, pady=6, sticky="ew")

    backup_status = ctk.CTkLabel(backup_card, text="", text_color=COLORS["error"], wraplength=340)
    backup_status.grid(row=3, column=0, padx=20, pady=(0, 6), sticky="w")

    def on_export_backup():
        pw = backup_pw_entry.get()
        if not pw:
            backup_status.configure(text="Enter a backup password first.", text_color=COLORS["error"])
            return
        out_path = filedialog.asksaveasfilename(
            title="Save vault backup as", defaultextension=".cmvb",
            initialfile="vault_backup.cmvb", filetypes=[("CipherMaster Vault Backup", "*.cmvb")],
        )
        if not out_path:
            return
        ok, res = export_vault(view.vault.db_path, out_path, pw)
        backup_status.configure(text=str(res), text_color=COLORS["primary"] if ok else COLORS["error"])
        Toast.show(view.winfo_toplevel(), "✅ Backup saved" if ok else "❌ Backup failed",
                   "success" if ok else "error")

    def on_restore_backup():
        pw = backup_pw_entry.get()
        if not pw:
            backup_status.configure(text="Enter the backup password first.", text_color=COLORS["error"])
            return
        in_path = filedialog.askopenfilename(
            title="Select vault backup to restore", filetypes=[("CipherMaster Vault Backup", "*.cmvb")],
        )
        if not in_path:
            return
        if not messagebox.askyesno(
            "Restore Vault",
            "This will REPLACE your current vault with the backup's contents. Continue?",
        ):
            return
        ok, res = restore_vault(in_path, view.vault.db_path, pw, overwrite=True)
        backup_status.configure(text=str(res), text_color=COLORS["primary"] if ok else COLORS["error"])
        if ok:
            Toast.show(view.winfo_toplevel(), "✅ Vault restored — please unlock again", "success")
            view.vault = VaultManager(db_path=view.vault.db_path)
            dialog.destroy()
            view._render()
        else:
            Toast.show(view.winfo_toplevel(), "❌ Restore failed", "error")

    backup_btn_row = ctk.CTkFrame(backup_card, fg_color="transparent")
    backup_btn_row.grid(row=4, column=0, padx=20, pady=(0, 20), sticky="ew")
    backup_btn_row.grid_columnconfigure((0, 1), weight=1)
    ctk.CTkButton(
        backup_btn_row, text="Export Backup", command=on_export_backup,
        fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED,
    ).grid(row=0, column=0, padx=(0, 6), sticky="ew")
    ctk.CTkButton(
        backup_btn_row, text="Restore Backup", command=on_restore_backup,
        fg_color=COLORS["bg"], hover_color=COLORS["surface"], corner_radius=RADIUS_MED,
    ).grid(row=0, column=1, padx=(6, 0), sticky="ew")


def _build_pdf_section(view, scroll) -> None:
    pdf_card = GlassCard(scroll)
    pdf_card.grid(row=2, column=0, sticky="ew", pady=(0, 12))
    pdf_card.grid_columnconfigure(0, weight=1)

    ctk.CTkLabel(
        pdf_card, text="📄 Export to PDF", font=(FONT_FAMILY, 15, "bold"), text_color=COLORS["primary"],
    ).grid(row=0, column=0, padx=20, pady=(20, 4), sticky="w")
    ctk.CTkLabel(
        pdf_card,
        text="Creates a printable PDF of all entries.\n"
             "⚠️ Contains plaintext passwords — the PDF\n"
             "itself is password-protected on open.",
        text_color=COLORS["text_dim"], justify="left",
    ).grid(row=1, column=0, padx=20, pady=(0, 10), sticky="w")

    pdf_pw_entry = ctk.CTkEntry(
        pdf_card, show="*", placeholder_text="PDF open password",
        fg_color=COLORS["bg"], corner_radius=RADIUS_MED,
    )
    pdf_pw_entry.grid(row=2, column=0, padx=20, pady=6, sticky="ew")

    pdf_status = ctk.CTkLabel(pdf_card, text="", text_color=COLORS["error"], wraplength=340)
    pdf_status.grid(row=3, column=0, padx=20, pady=(0, 6), sticky="w")

    def on_export_pdf():
        ok, entries = view.vault.get_entries()
        if not ok or not entries:
            pdf_status.configure(text="No entries to export.", text_color=COLORS["error"])
            return
        full_entries = []
        for e in entries:
            ok2, full = view.vault.get_entry(e["id"])
            if ok2:
                full_entries.append(full)
        out_path = filedialog.asksaveasfilename(
            title="Save vault PDF as", defaultextension=".pdf",
            initialfile="vault_export.pdf", filetypes=[("PDF document", "*.pdf")],
        )
        if not out_path:
            return
        ok3, res = export_entries_to_pdf(full_entries, out_path, pdf_password=pdf_pw_entry.get() or None)
        pdf_status.configure(text=str(res), text_color=COLORS["primary"] if ok3 else COLORS["error"])
        Toast.show(view.winfo_toplevel(), "✅ PDF exported" if ok3 else "❌ Export failed",
                   "success" if ok3 else "error")

    ctk.CTkButton(
        pdf_card, text="Export Vault to PDF", command=on_export_pdf,
        fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED,
    ).grid(row=4, column=0, padx=20, pady=(0, 20), sticky="ew")


def _build_danger_section(view, dialog, scroll) -> None:
    danger_card = GlassCard(scroll, border_color=COLORS["error"])
    danger_card.grid(row=3, column=0, sticky="ew", pady=(0, 12))
    danger_card.grid_columnconfigure(0, weight=1)

    ctk.CTkLabel(
        danger_card, text="💀 Danger Zone", font=(FONT_FAMILY, 15, "bold"), text_color=COLORS["error"],
    ).grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

    def on_manual_wipe():
        if not messagebox.askyesno(
            "Wipe Vault",
            "This will permanently delete the ENTIRE vault and all entries. This cannot be undone. Continue?",
        ):
            return
        view.vault.panic_wipe()
        dialog.destroy()
        Toast.show(view.winfo_toplevel(), "Vault wiped.", "success")
        view._render()

    DangerButton(
        danger_card, text="💀 Wipe Entire Vault Now", command=on_manual_wipe,
    ).grid(row=1, column=0, padx=20, pady=(0, 20), sticky="ew")
