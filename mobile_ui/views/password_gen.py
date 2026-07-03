"""Mobile Password Generator."""
import flet as ft
from mobile_ui.views.base import BaseView
from mobile_ui.components.widgets import card, neon_button, toast
from mobile_ui.theme import COLORS as C, PAD
from core import password_gen as pg

_STRENGTH_COLORS = {
    "Very Weak":"#EF4444","Weak":"#F97316",
    "Fair":"#EAB308","Strong":"#22C55E","Very Strong":"#00FFC2",
}


class PasswordGenView(BaseView):
    def build(self) -> ft.Control:
        result_txt = ft.Text("", size=18, weight=ft.FontWeight.BOLD,
                              color=C["primary"], selectable=True,
                              text_align=ft.TextAlign.CENTER)
        strength_lbl = ft.Text("", size=12, color=C["text_dim"],
                                text_align=ft.TextAlign.CENTER)
        strength_bar = ft.ProgressBar(value=0, color=C["text_dim"], bgcolor=C["bg"])

        length_sl = ft.Slider(min=8, max=64, value=16, divisions=56,
                              label="{value} chars",
                              active_color=C["primary"],
                              thumb_color=C["primary"])
        symbols_sw = ft.Switch(label="Include symbols", value=True,
                               active_color=C["primary"])
        mode_sw = ft.Switch(label="Passphrase mode", value=False,
                            active_color=C["secondary"])
        words_sl = ft.Slider(min=3, max=8, value=4, divisions=5,
                              label="{value} words",
                              active_color=C["secondary"],
                              thumb_color=C["secondary"])

        def _generate(e):
            if mode_sw.value:
                ok, res = pg.generate_passphrase(word_count=int(words_sl.value))
            else:
                ok, res = pg.generate_password(
                    int(length_sl.value), use_symbols=symbols_sw.value)
            if ok:
                result_txt.value    = res["password"]
                strength_lbl.value  = f"{res['strength']} · {res['bits']} bits"
                col = _STRENGTH_COLORS.get(res["strength"], C["text_dim"])
                strength_lbl.color  = col
                strength_bar.color  = col
                strength_bar.value  = min(res["bits"] / 128, 1.0)
                self.page.update()

        def _copy(e):
            if result_txt.value:
                self.page.set_clipboard(result_txt.value)
                toast(self.page, "Password copied!")

        return ft.Container(
            content=self._scrollable(
                ft.Container(
                    content=ft.Text("🎲  Password Generator", size=18,
                                    weight=ft.FontWeight.BOLD, color=C["primary"]),
                    padding=ft.padding.only(left=PAD, top=PAD, bottom=4),
                ),
                ft.Container(
                    content=card(ft.Column([
                        # Result
                        ft.Container(
                            content=ft.Column([
                                result_txt,
                                strength_bar,
                                strength_lbl,
                            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                               spacing=6),
                            bgcolor=C["bg"],
                            border_radius=12,
                            padding=16,
                        ),
                        # Options
                        ft.Text("Length", size=12, color=C["text_dim"]),
                        length_sl,
                        symbols_sw,
                        ft.Divider(height=1, color=C["secondary"]),
                        mode_sw,
                        words_sl,
                        # Buttons
                        ft.Row([
                            neon_button("Generate", _generate, width=150),
                            ft.ElevatedButton(
                                "📋 Copy", on_click=_copy, width=120,
                                style=ft.ButtonStyle(
                                    bgcolor=C["secondary"], color="#FFF",
                                    shape=ft.RoundedRectangleBorder(radius=12),
                                ),
                            ),
                        ], spacing=10),
                    ], spacing=10)),
                    padding=ft.padding.symmetric(horizontal=PAD),
                ),
                ft.Container(height=PAD),
            ),
            expand=True,
        )
