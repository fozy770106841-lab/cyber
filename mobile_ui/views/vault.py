"""Mobile Vault View."""
import flet as ft
from mobile_ui.views.base import BaseView
from mobile_ui.components.widgets import (
    card, section_title, label, neon_button, danger_button,
    text_field, divider, toast,
)
from mobile_ui.theme import COLORS as C, PAD
from core.database import VaultManager
from core.password_gen import calculate_entropy


class VaultView(BaseView):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._vault  = VaultManager()
        self._screen = "lock"   # lock | setup | list | add | view

    def build(self) -> ft.Control:
        self._container = ft.Container(expand=True)
        self._render()
        return self._container

    def _render(self):
        if not self._vault.is_initialized():
            self._container.content = self._setup_screen()
        elif not self._vault.is_unlocked():
            self._container.content = self._lock_screen()
        else:
            self._container.content = self._list_screen()
        try: self.page.update()
        except: pass

    # ── Setup ──────────────────────────────────────────────────────────
    def _setup_screen(self):
        pw1 = text_field("Master Password", password=True)
        pw2 = text_field("Confirm Password", password=True)
        status = ft.Text("", color=C["error"], size=12)

        # Entropy bar
        bar = ft.ProgressBar(value=0, color=C["text_dim"], bgcolor=C["bg"])
        str_lbl = ft.Text("", size=11, color=C["text_dim"])

        def _on_type(e):
            pw = pw1.value or ""
            if not pw: bar.value = 0; str_lbl.value = ""; self.page.update(); return
            res = calculate_entropy(pw)
            colors = {"Very Weak":"#EF4444","Weak":"#F97316",
                      "Fair":"#EAB308","Strong":"#22C55E","Very Strong":C["primary"]}
            bar.color = colors.get(res["strength"], C["text_dim"])
            bar.value = min(res["bits"] / 128, 1.0)
            str_lbl.value = f"{res['strength']} · {res['bits']} bits"
            self.page.update()

        pw1.on_change = _on_type

        def _submit(e):
            if pw1.value != pw2.value:
                status.value = "❌ Passwords don't match"; self.page.update(); return
            res = calculate_entropy(pw1.value)
            if res["bits"] < 40:
                status.value = f"⚠️ Too weak ({res['strength']})"; self.page.update(); return
            ok, msg = self._vault.setup_master_password(pw1.value)
            if ok: self._render()
            else: status.value = f"❌ {msg}"; self.page.update()

        return self._centred_card([
            ft.Text("🔒", size=56, text_align=ft.TextAlign.CENTER),
            ft.Text("Create Vault", size=20, weight=ft.FontWeight.BOLD,
                    color=C["primary"], text_align=ft.TextAlign.CENTER),
            ft.Text("Your master password is never stored — not even a hash.",
                    size=11, color=C["text_dim"], text_align=ft.TextAlign.CENTER),
            pw1, bar, str_lbl, pw2, status,
            neon_button("Create Vault  →", _submit, width=280),
        ])

    # ── Lock ───────────────────────────────────────────────────────────
    def _lock_screen(self):
        pw = text_field("Master Password", password=True)
        status = ft.Text("", color=C["error"], size=12)

        def _unlock(e):
            ok, msg = self._vault.unlock(pw.value or "")
            if ok: self._render()
            else:
                status.value = "❌ Wrong password"
                self.page.update()

        pw.on_submit = _unlock

        return self._centred_card([
            ft.Text("🔐", size=56, text_align=ft.TextAlign.CENTER),
            ft.Text("Unlock Vault", size=20, weight=ft.FontWeight.BOLD,
                    color=C["primary"], text_align=ft.TextAlign.CENTER),
            pw, status,
            neon_button("Unlock  →", _unlock, width=280),
        ])

    # ── List ───────────────────────────────────────────────────────────
    def _list_screen(self):
        ok, entries = self._vault.get_entries()
        items = entries if ok else []

        search = ft.TextField(
            hint_text="Search…", prefix_icon=ft.icons.SEARCH_ROUNDED,
            border_color=C["secondary"], focused_border_color=C["primary"],
            bgcolor=C["bg"], text_style=ft.TextStyle(color=C["text"]),
            border_radius=12, height=42,
        )

        rows = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO)

        def _build_rows(filter_text=""):
            rows.controls.clear()
            for e in items:
                if filter_text.lower() not in e["service"].lower():
                    continue
                rows.controls.append(
                    ft.Container(
                        content=ft.Row([
                            ft.Column([
                                ft.Text(e["service"],
                                        size=14, weight=ft.FontWeight.BOLD,
                                        color=C["text"]),
                                ft.Text(e.get("username",""),
                                        size=11, color=C["text_dim"]),
                            ], spacing=2, expand=True),
                            ft.Icon(ft.icons.CHEVRON_RIGHT_ROUNDED,
                                    color=C["text_dim"]),
                        ]),
                        bgcolor=C["surface"],
                        border_radius=12,
                        padding=ft.padding.symmetric(horizontal=14, vertical=10),
                        border=ft.border.all(1, C["secondary"]),
                        on_click=lambda e2, eid=e["id"]: self._open_entry(eid),
                        ink=True,
                    )
                )
            if not rows.controls:
                rows.controls.append(
                    ft.Text("No entries yet — tap + to add one.",
                            color=C["text_dim"], size=12,
                            text_align=ft.TextAlign.CENTER)
                )
            self.page.update()

        search.on_change = lambda e: _build_rows(e.control.value)
        _build_rows()

        return ft.Column([
            ft.Container(
                content=ft.Row([
                    ft.Text("🗄️  Vault", size=18,
                            weight=ft.FontWeight.BOLD, color=C["primary"]),
                    ft.Container(expand=True),
                    ft.IconButton(
                        icon=ft.icons.LOCK_ROUNDED,
                        icon_color=C["text_dim"],
                        tooltip="Lock",
                        on_click=lambda e: self._lock(),
                    ),
                    ft.IconButton(
                        icon=ft.icons.ADD_ROUNDED,
                        icon_color=C["primary"],
                        tooltip="New entry",
                        on_click=lambda e: self._open_add(),
                    ),
                ]),
                padding=ft.padding.symmetric(horizontal=PAD, vertical=10),
            ),
            ft.Container(
                content=search,
                padding=ft.padding.symmetric(horizontal=PAD),
            ),
            ft.Container(
                content=rows,
                padding=ft.padding.symmetric(horizontal=PAD),
                expand=True,
            ),
        ], spacing=8, expand=True)

    # ── Add entry ──────────────────────────────────────────────────────
    def _open_add(self):
        svc  = text_field("Service / Website")
        user = text_field("Username / Email")
        pw   = text_field("Password", password=True)
        note = text_field("Notes", multiline=True)
        cat  = text_field("Category", hint="e.g. Social, Banking")
        status = ft.Text("", color=C["error"], size=12)

        # Entropy bar
        ent_bar = ft.ProgressBar(value=0, color=C["text_dim"], bgcolor=C["bg"])
        ent_lbl = ft.Text("", size=11, color=C["text_dim"])

        def _pw_change(e):
            val = pw.value or ""
            if not val: ent_bar.value = 0; ent_lbl.value = ""; self.page.update(); return
            res = calculate_entropy(val)
            colors = {"Very Weak":"#EF4444","Weak":"#F97316",
                      "Fair":"#EAB308","Strong":"#22C55E","Very Strong":C["primary"]}
            ent_bar.color = colors.get(res["strength"], C["text_dim"])
            ent_bar.value = min(res["bits"] / 128, 1.0)
            ent_lbl.value = f"{res['strength']} · {res['bits']} bits"
            self.page.update()

        pw.on_change = _pw_change

        def _save(e):
            if not svc.value:
                status.value = "Service name is required"; self.page.update(); return
            ok, msg = self._vault.add_entry(
                svc.value, user.value or "", pw.value or "",
                notes=note.value or "", category=cat.value or "",
            )
            if ok:
                toast(self.page, "✅ Entry saved")
                self._render()
            else:
                status.value = f"❌ {msg}"; self.page.update()

        self.page.dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("➕  New Entry", color=C["primary"]),
            bgcolor=C["surface"],
            content=ft.Container(
                content=ft.Column([
                    svc, user, pw, ent_bar, ent_lbl, note, cat, status,
                ], spacing=8, scroll=ft.ScrollMode.AUTO),
                width=340, height=420,
            ),
            actions=[
                ft.TextButton("Cancel",
                              on_click=lambda e: self._close_dialog()),
                ft.ElevatedButton(
                    "Save",
                    on_click=_save,
                    style=ft.ButtonStyle(
                        bgcolor=C["primary"], color="#0B0F19",
                    ),
                ),
            ],
        )
        self.page.dialog.open = True
        self.page.update()

    def _open_entry(self, entry_id: int):
        ok, e = self._vault.get_entry(entry_id)
        if not ok: return

        copied = ft.Text("", color=C["primary"], size=11)

        def _copy(text):
            self.page.set_clipboard(text)
            copied.value = "Copied!"
            self.page.update()

        def _delete(ev):
            ok2, _ = self._vault.delete_entry(entry_id)
            if ok2:
                self._close_dialog()
                self._render()
                toast(self.page, "Deleted")

        self.page.dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(e["service"], color=C["primary"]),
            bgcolor=C["surface"],
            content=ft.Container(
                content=ft.Column([
                    _info_row("👤 Username", e["username"], lambda ev: _copy(e["username"])),
                    _info_row("🔑 Password", "••••••••", lambda ev: _copy(e["password"])),
                    ft.Text(f"🏷️  {e.get('category','—')}", size=12, color=C["text_dim"]),
                    ft.Text(f"📝  {e.get('notes','—')}", size=12, color=C["text_dim"]),
                    copied,
                ], spacing=10),
                width=310,
            ),
            actions=[
                ft.TextButton("Close", on_click=lambda e: self._close_dialog()),
                ft.TextButton("Delete", on_click=_delete,
                              style=ft.ButtonStyle(color=C["error"])),
            ],
        )
        self.page.dialog.open = True
        self.page.update()

    def _lock(self):
        self._vault.lock()
        self._render()

    def _close_dialog(self):
        if self.page.dialog:
            self.page.dialog.open = False
        self.page.update()

    def _centred_card(self, controls):
        return ft.Container(
            content=ft.Column(
                controls=[
                    ft.Container(
                        content=card(
                            ft.Column(controls, spacing=12,
                                      horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                            padding=24,
                        ),
                        width=320,
                    )
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
            ),
            expand=True,
        )


def _info_row(label: str, value: str, on_copy) -> ft.Row:
    return ft.Row([
        ft.Column([
            ft.Text(label, size=11, color="#94A3B8"),
            ft.Text(value, size=13, color="#E2E8F0"),
        ], spacing=1, expand=True),
        ft.IconButton(
            icon=ft.icons.COPY_ROUNDED, icon_size=16,
            icon_color="#94A3B8", on_click=on_copy,
        ),
    ])
