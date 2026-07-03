"""
desktop_ui/views/audit_log_view.py
=====================================
Audit Log Viewer — surfaces VaultManager.get_logs(), which has been
recording every vault action (unlock attempts, entries added/updated/
deleted, panic events, etc.) since the Vault screen was first built, but
had no UI to actually view it until now.

Reuses the SAME VaultManager instance the Vault screen uses (same DB path)
so log entries from both screens line up — but creates its own VaultManager
object since each view is independent; both point at the same vault.db file
so the underlying data is identical, only the in-memory unlock state differs
per screen.
"""
import customtkinter as ctk

from core.database import VaultManager
from desktop_ui.components.widgets import GlassCard, Toast
from desktop_ui.theme import COLORS, FONT_FAMILY, PAD, RADIUS_MED

ACTION_ICONS = {
    "vault_initialized": "🆕", "vault_unlocked": "🔓", "vault_locked": "🔒",
    "unlock_failed": "⚠️", "entry_added": "➕", "entry_updated": "✏️",
    "entry_deleted": "🗑️", "panic_password_set": "🚨",
}


class AuditLogView(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.vault = VaultManager()  # same db_path default as VaultView -> same vault.db
        self._build_ui()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(self, text="📜 Audit Log", font=(FONT_FAMILY, 22, "bold"),
                     text_color=COLORS["primary"]).grid(row=0, column=0, sticky="w", padx=PAD, pady=(PAD, 2))
        ctk.CTkLabel(
            self,
            text="A record of every vault action. Unlock the Vault tab first to see decrypted details.",
            font=(FONT_FAMILY, 12), text_color=COLORS["text_dim"],
        ).grid(row=1, column=0, sticky="w", padx=PAD, pady=(0, PAD))

        top_row = ctk.CTkFrame(self, fg_color="transparent")
        top_row.grid(row=1, column=0, sticky="e", padx=PAD)
        ctk.CTkButton(
            top_row, text="🔄 Refresh", command=self._refresh,
            fg_color=COLORS["secondary"], hover_color="#6D28D9", corner_radius=RADIUS_MED, width=100,
        ).pack(side="right")

        self.list_frame = ctk.CTkScrollableFrame(self, fg_color=COLORS["surface"], corner_radius=20, label_text="")
        self.list_frame.grid(row=2, column=0, sticky="nsew", padx=PAD, pady=(0, PAD))
        self.list_frame.grid_columnconfigure(0, weight=1)

        self._refresh()

    def _refresh(self):
        for w in self.list_frame.winfo_children():
            w.destroy()

        ok, logs = self.vault.get_logs(limit=200)
        if not ok:
            ctk.CTkLabel(self.list_frame, text=str(logs), text_color=COLORS["error"]).pack(pady=20)
            return
        if not logs:
            ctk.CTkLabel(self.list_frame, text="No log entries yet.", text_color=COLORS["text_dim"]).pack(pady=20)
            return

        for entry in logs:
            row = ctk.CTkFrame(self.list_frame, fg_color=COLORS["bg"], corner_radius=RADIUS_MED)
            row.pack(fill="x", padx=10, pady=4)
            row.grid_columnconfigure(1, weight=1)

            icon = ACTION_ICONS.get(entry["action"], "•")
            ctk.CTkLabel(row, text=icon, font=(FONT_FAMILY, 14)).grid(row=0, column=0, padx=(14, 6), pady=8)

            action_label = entry["action"].replace("_", " ").title()
            text = action_label
            if entry.get("detail") and entry["detail"] not in ("", "[locked]"):
                text += f"  —  {entry['detail']}"
            color = COLORS["error"] if entry["action"] == "unlock_failed" else COLORS["text"]
            ctk.CTkLabel(row, text=text, text_color=color, anchor="w").grid(
                row=0, column=1, padx=4, pady=8, sticky="w"
            )

            ctk.CTkLabel(
                row, text=entry["timestamp"][:19].replace("T", " "), text_color=COLORS["text_dim"],
                font=(FONT_FAMILY, 10),
            ).grid(row=0, column=2, padx=(4, 14), pady=8)
