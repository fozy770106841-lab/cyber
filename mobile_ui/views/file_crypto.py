"""Mobile File Encryption."""
import os, threading
import flet as ft
from mobile_ui.views.base import BaseView
from mobile_ui.components.widgets import card, neon_button, text_field, toast
from mobile_ui.theme import COLORS as C, PAD
from core import file_crypto as fc, workspace as ws


class FileCryptoView(BaseView):
    def build(self) -> ft.Control:
        selected_path  = [None]
        path_lbl = ft.Text("No file selected", size=12,
                            color=C["text_dim"], text_align=ft.TextAlign.CENTER)
        pw_tf    = text_field("Encryption Password", password=True)
        mode_sw  = ft.Switch(label="Decrypt mode", value=False,
                             active_color=C["primary"])
        prog     = ft.ProgressBar(visible=False, color=C["primary"],
                                   bgcolor=C["bg"])
        status   = ft.Text("", size=12, color=C["text_dim"])

        # File picker
        picker = ft.FilePicker(on_result=lambda e: _on_pick(e))
        self.page.overlay.append(picker)

        def _on_pick(e: ft.FilePickerResultEvent):
            if e.files:
                selected_path[0] = e.files[0].path
                path_lbl.value   = os.path.basename(e.files[0].path)
                path_lbl.color   = C["primary"]
                self.page.update()

        def _run(e):
            if not selected_path[0]:
                toast(self.page, "Select a file first", success=False); return
            if not pw_tf.value:
                toast(self.page, "Enter password", success=False); return
            prog.visible = True; status.value = "Working…"
            self.page.update()

            def _worker():
                try:
                    src = selected_path[0]
                    out_dir = ws.workspace_path(
                        "decrypted" if mode_sw.value else "encrypted")
                    os.makedirs(out_dir, exist_ok=True)
                    if mode_sw.value:
                        ok, res = fc.decrypt_file(src, pw_tf.value, out_dir)
                    else:
                        ok, res = fc.encrypt_file(src, pw_tf.value, out_dir)
                    def _done():
                        prog.visible = False
                        if ok:
                            out = res.get("output_path","")
                            status.value = f"✅ Saved: {os.path.basename(out)}"
                            status.color = C["primary"]
                        else:
                            status.value = f"❌ {res}"
                            status.color = C["error"]
                        self.page.update()
                    self.page.run_thread(_done)
                except Exception as ex:
                    def _err():
                        prog.visible = False
                        status.value = f"❌ {ex}"
                        status.color = C["error"]
                        self.page.update()
                    self.page.run_thread(_err)

            threading.Thread(target=_worker, daemon=True).start()

        return ft.Container(
            content=self._scrollable(
                ft.Container(
                    content=ft.Text("📁  File Encryption", size=18,
                                    weight=ft.FontWeight.BOLD, color=C["primary"]),
                    padding=ft.padding.only(left=PAD, top=PAD, bottom=4),
                ),
                ft.Container(
                    content=card(ft.Column([
                        # Drop zone / pick
                        ft.Container(
                            content=ft.Column([
                                ft.Icon(ft.icons.FOLDER_OPEN_ROUNDED,
                                        size=40, color=C["secondary"]),
                                path_lbl,
                                neon_button(
                                    "Choose File",
                                    lambda e: picker.pick_files(
                                        allow_multiple=False,
                                        dialog_title="Select file to encrypt/decrypt",
                                    ),
                                    width=200,
                                ),
                            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                               spacing=8),
                            bgcolor=C["bg"],
                            border_radius=16,
                            border=ft.border.all(2, C["secondary"]),
                            padding=24,
                            alignment=ft.alignment.center,
                        ),
                        pw_tf,
                        mode_sw,
                        prog,
                        ft.ElevatedButton(
                            "Run  ▶",
                            on_click=_run,
                            width=float("inf"),
                            style=ft.ButtonStyle(
                                bgcolor=C["secondary"], color="#FFFFFF",
                                shape=ft.RoundedRectangleBorder(radius=12),
                                padding=ft.padding.symmetric(vertical=14),
                            ),
                        ),
                        status,
                    ], spacing=12)),
                    padding=ft.padding.symmetric(horizontal=PAD),
                ),
                ft.Container(height=PAD),
            ),
            expand=True,
        )
