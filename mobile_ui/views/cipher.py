"""Mobile Cipher Workbench."""
import flet as ft
from mobile_ui.views.base import BaseView
from mobile_ui.components.widgets import card, section_title, neon_button, text_field, toast
from mobile_ui.theme import COLORS as C, PAD
from core import ciphers as c

_CIPHER_LIST = [
    ("caesar",       "Caesar"),
    ("rot13",        "ROT-13"),
    ("atbash",       "Atbash"),
    ("vigenere",     "Vigenère"),
    ("aes256gcm",    "AES-256-GCM"),
]


class CipherView(BaseView):
    def build(self) -> ft.Control:
        selected = ft.Ref[str]()
        selected.current = "caesar"

        cipher_dd = ft.Dropdown(
            label="Cipher",
            options=[ft.dropdown.Option(k, v) for k, v in _CIPHER_LIST],
            value="caesar",
            border_color=C["secondary"],
            focused_border_color=C["primary"],
            bgcolor=C["bg"],
            color=C["text"],
            border_radius=12,
            on_change=lambda e: setattr(selected, "current", e.control.value),
        )

        input_tf  = text_field("Input text", multiline=True)
        key_tf    = text_field("Key / Password", hint="Leave empty if not needed")
        output_tf = ft.TextField(
            label="Output",
            read_only=True,
            multiline=True,
            min_lines=3,
            border_color=C["secondary"],
            bgcolor=C["bg"],
            color=C["primary"],
            border_radius=12,
        )
        status = ft.Text("", size=12, color=C["error"])

        def _run(mode: str):
            text = input_tf.value or ""
            key  = key_tf.value  or ""
            ch   = selected.current or "caesar"
            try:
                if ch == "caesar":
                    shift = int(key) if key.isdigit() else 3
                    ok, res = (c.caesar_encrypt if mode=="e" else c.caesar_decrypt)(text, shift)
                elif ch == "rot13":
                    ok, res = c.rot13(text)
                elif ch == "atbash":
                    ok, res = c.atbash(text)
                elif ch == "vigenere":
                    ok, res = (c.vigenere_encrypt if mode=="e" else c.vigenere_decrypt)(text, key or "KEY")
                elif ch == "aes256gcm":
                    ok, res = (c.aes_gcm_encrypt_text if mode=="e" else c.aes_gcm_decrypt_text)(text, key or "")
                else:
                    ok, res = False, "Unknown cipher"
            except Exception as ex:
                ok, res = False, str(ex)

            if ok:
                output_tf.value = str(res)
                status.value    = ""
            else:
                output_tf.value = ""
                status.value    = f"❌ {res}"
            self.page.update()

        def _copy(e):
            if output_tf.value:
                self.page.set_clipboard(output_tf.value)
                toast(self.page, "Copied!")

        return ft.Container(
            content=self._scrollable(
                ft.Container(
                    content=ft.Text("🔤  Cipher Workbench", size=18,
                                    weight=ft.FontWeight.BOLD,
                                    color=C["primary"]),
                    padding=ft.padding.only(left=PAD, right=PAD,
                                            top=PAD, bottom=4),
                ),
                ft.Container(
                    content=card(ft.Column([
                        cipher_dd, input_tf, key_tf,
                        ft.Row([
                            neon_button("Encrypt", lambda e: _run("e"), width=140),
                            ft.ElevatedButton(
                                "Decrypt",
                                on_click=lambda e: _run("d"),
                                width=140,
                                style=ft.ButtonStyle(
                                    bgcolor=C["secondary"], color="#FFFFFF",
                                    shape=ft.RoundedRectangleBorder(radius=12),
                                ),
                            ),
                        ], spacing=10),
                        status, output_tf,
                        ft.TextButton(
                            "📋 Copy Result",
                            on_click=_copy,
                            style=ft.ButtonStyle(color=C["primary"]),
                        ),
                    ], spacing=10)),
                    padding=ft.padding.symmetric(horizontal=PAD),
                ),
                ft.Container(height=PAD),
            ),
            expand=True,
        )
