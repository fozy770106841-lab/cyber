"""Mobile Encrypted Notes."""
import flet as ft
from mobile_ui.views.base import BaseView
from mobile_ui.components.widgets import card, neon_button, text_field, toast
from mobile_ui.theme import COLORS as C, PAD
from core.notes import NotesManager


class NotesView(BaseView):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._mgr = NotesManager()

    def build(self) -> ft.Control:
        self._container = ft.Container(expand=True)
        self._render()
        return self._container

    def _render(self):
        if not self._mgr.is_initialized():
            self._container.content = self._setup_screen()
        elif not self._mgr.is_unlocked():
            self._container.content = self._lock_screen()
        else:
            self._container.content = self._list_screen()
        try: self.page.update()
        except: pass

    def _setup_screen(self):
        pw = text_field("Notes Password", password=True)
        st = ft.Text("", color=C["error"], size=12)
        def _submit(e):
            ok, msg = self._mgr.setup_master_password(pw.value or "")
            if ok: self._render()
            else: st.value = f"❌ {msg}"; self.page.update()
        return self._centre([
            ft.Text("📝", size=56, text_align=ft.TextAlign.CENTER),
            ft.Text("Create Notes Password", size=18,
                    weight=ft.FontWeight.BOLD, color=C["primary"],
                    text_align=ft.TextAlign.CENTER),
            pw, st,
            neon_button("Create →", _submit, width=260),
        ])

    def _lock_screen(self):
        pw = text_field("Notes Password", password=True)
        st = ft.Text("", color=C["error"], size=12)
        def _unlock(e):
            ok, msg = self._mgr.unlock(pw.value or "")
            if ok: self._render()
            else: st.value = "❌ Wrong password"; self.page.update()
        pw.on_submit = _unlock
        return self._centre([
            ft.Text("📝", size=56, text_align=ft.TextAlign.CENTER),
            ft.Text("Unlock Notes", size=18, weight=ft.FontWeight.BOLD,
                    color=C["primary"], text_align=ft.TextAlign.CENTER),
            pw, st, neon_button("Unlock →", _unlock, width=260),
        ])

    def _list_screen(self):
        ok, notes = self._mgr.list_notes()
        rows = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO)
        for n in (notes if ok else []):
            rows.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Text(n["title"], size=14,
                                color=C["text"], expand=True),
                        ft.Icon(ft.icons.CHEVRON_RIGHT_ROUNDED,
                                color=C["text_dim"]),
                    ]),
                    bgcolor=C["surface"], border_radius=12,
                    padding=ft.padding.symmetric(horizontal=14, vertical=12),
                    border=ft.border.all(1, C["secondary"]),
                    on_click=lambda e, nid=n["id"]: self._view_note(nid),
                    ink=True,
                )
            )
        if not rows.controls:
            rows.controls.append(
                ft.Text("No notes yet.", color=C["text_dim"], size=12,
                        text_align=ft.TextAlign.CENTER)
            )
        return ft.Column([
            ft.Container(
                content=ft.Row([
                    ft.Text("📝  Notes", size=18,
                            weight=ft.FontWeight.BOLD, color=C["primary"]),
                    ft.Container(expand=True),
                    ft.IconButton(ft.icons.ADD_ROUNDED,
                                  icon_color=C["primary"],
                                  on_click=lambda e: self._add_note()),
                ]),
                padding=ft.padding.symmetric(horizontal=PAD, vertical=10),
            ),
            ft.Container(content=rows,
                         padding=ft.padding.symmetric(horizontal=PAD),
                         expand=True),
        ], spacing=4, expand=True)

    def _add_note(self):
        title = text_field("Title")
        body  = text_field("Body", multiline=True)
        st    = ft.Text("", color=C["error"], size=12)
        def _save(e):
            if not title.value: st.value = "Title required"; self.page.update(); return
            ok, msg = self._mgr.add_note(title.value, body.value or "")
            if ok:
                self._close_dialog()
                self._render()
                toast(self.page, "Note saved")
            else: st.value = f"❌ {msg}"; self.page.update()
        self.page.dialog = ft.AlertDialog(
            modal=True, bgcolor=C["surface"],
            title=ft.Text("New Note", color=C["primary"]),
            content=ft.Container(
                content=ft.Column([title, body, st], spacing=8,
                                   scroll=ft.ScrollMode.AUTO),
                width=320, height=300,
            ),
            actions=[
                ft.TextButton("Cancel", on_click=lambda e: self._close_dialog()),
                ft.ElevatedButton("Save", on_click=_save,
                                   style=ft.ButtonStyle(bgcolor=C["primary"],
                                                         color="#0B0F19")),
            ],
        )
        self.page.dialog.open = True; self.page.update()

    def _view_note(self, note_id):
        ok, n = self._mgr.get_note(note_id)
        if not ok: return
        def _delete(e):
            self._mgr.delete_note(note_id)
            self._close_dialog(); self._render()
        self.page.dialog = ft.AlertDialog(
            modal=True, bgcolor=C["surface"],
            title=ft.Text(n["title"], color=C["primary"]),
            content=ft.Container(
                content=ft.Text(n["body"], size=13, color=C["text"],
                                selectable=True),
                width=320, height=280, scroll=ft.ScrollMode.AUTO,
            ),
            actions=[
                ft.TextButton("Close", on_click=lambda e: self._close_dialog()),
                ft.TextButton("Delete", on_click=_delete,
                              style=ft.ButtonStyle(color=C["error"])),
            ],
        )
        self.page.dialog.open = True; self.page.update()

    def _close_dialog(self):
        if self.page.dialog: self.page.dialog.open = False
        self.page.update()

    def _centre(self, controls):
        return ft.Container(
            content=ft.Column(
                [ft.Container(
                    content=card(ft.Column(controls, spacing=12,
                                          horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                 padding=24),
                    width=320,
                )],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
            ), expand=True,
        )
