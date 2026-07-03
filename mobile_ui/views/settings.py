"""Mobile Settings."""
import flet as ft
from mobile_ui.views.base import BaseView
from mobile_ui.components.widgets import card, neon_button, text_field
from mobile_ui.theme import COLORS as C, PAD
from core.password_gen import calculate_entropy

_STRENGTH_COLORS = {
    "Very Weak":"#EF4444","Weak":"#F97316",
    "Fair":"#EAB308","Strong":"#22C55E","Very Strong":"#00FFC2",
}


class SettingsView(BaseView):
    def build(self) -> ft.Control:
        # Language
        lang_seg = ft.SegmentedButton(
            segments=[
                ft.Segment(value="en", label=ft.Text("English")),
                ft.Segment(value="ar", label=ft.Text("العربية")),
            ],
            selected={"en"},
            on_change=lambda e: None,
            style=ft.ButtonStyle(
                bgcolor={ft.ControlState.SELECTED: C["primary"]},
                color={ft.ControlState.SELECTED: "#0B0F19",
                       ft.ControlState.DEFAULT:  C["text"]},
            ),
        )

        # Master password health
        mp_entry = text_field("Type master password to check",
                              password=True)
        mp_bar   = ft.ProgressBar(value=0, color=C["text_dim"],
                                   bgcolor=C["bg"])
        mp_lbl   = ft.Text("", size=12, color=C["text_dim"])

        def _on_mp(e):
            pw = mp_entry.value or ""
            if not pw: mp_bar.value=0; mp_lbl.value=""; self.page.update(); return
            res = calculate_entropy(pw)
            col = _STRENGTH_COLORS.get(res["strength"], C["text_dim"])
            mp_bar.color = col; mp_bar.value = min(res["bits"]/128, 1.0)
            mp_lbl.value = f"{res['strength']} · {res['bits']} bits"
            mp_lbl.color = col
            self.page.update()

        mp_entry.on_change = _on_mp

        # Shortcuts card
        shortcuts = [
            ("Ctrl+L",        "Lock vault"),
            ("Ctrl+N",        "New entry"),
            ("Ctrl+1…9",      "Switch tab"),
            ("Ctrl+Shft+Del", "Panic wipe"),
        ]
        kb_rows = [
            ft.Row([
                ft.Text(k, size=12, weight=ft.FontWeight.BOLD,
                        color=C["primary"], width=130),
                ft.Text(d, size=12, color=C["text_dim"]),
            ])
            for k, d in shortcuts
        ]

        return ft.Container(
            content=self._scrollable(
                ft.Container(
                    content=ft.Text("⚙️  Settings", size=18,
                                    weight=ft.FontWeight.BOLD, color=C["primary"]),
                    padding=ft.padding.only(left=PAD, top=PAD, bottom=4),
                ),
                ft.Container(
                    content=card(ft.Column([
                        ft.Text("🌐  Language", size=13,
                                weight=ft.FontWeight.BOLD, color=C["text"]),
                        lang_seg,
                    ], spacing=10)),
                    padding=ft.padding.symmetric(horizontal=PAD),
                ),
                ft.Container(
                    content=card(ft.Column([
                        ft.Text("🔑  Master Password Health", size=13,
                                weight=ft.FontWeight.BOLD, color=C["text"]),
                        ft.Text("Test strength without storing anything.",
                                size=11, color=C["text_dim"]),
                        mp_entry, mp_bar, mp_lbl,
                    ], spacing=8)),
                    padding=ft.padding.symmetric(horizontal=PAD),
                ),
                ft.Container(
                    content=card(ft.Column([
                        ft.Text("⌨️  Keyboard Shortcuts (Desktop)", size=13,
                                weight=ft.FontWeight.BOLD, color=C["text"]),
                        *kb_rows,
                    ], spacing=8)),
                    padding=ft.padding.symmetric(horizontal=PAD),
                ),
                ft.Container(
                    content=card(ft.Column([
                        ft.Text("ℹ️  About", size=13,
                                weight=ft.FontWeight.BOLD, color=C["text"]),
                        ft.Text("CipherMaster Pro v7.0", size=12,
                                color=C["text_dim"]),
                        ft.Text("Zero-knowledge · AES-256-GCM · RSA-4096",
                                size=11, color=C["text_dim"]),
                    ], spacing=6)),
                    padding=ft.padding.symmetric(horizontal=PAD),
                ),
                ft.Container(height=PAD),
            ),
            expand=True,
        )
