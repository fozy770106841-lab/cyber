"""Reusable Flet widgets for CipherMaster mobile."""
import flet as ft
from mobile_ui.theme import COLORS as C, PAD, RADIUS_MED, RADIUS_LARGE


def card(content, padding=PAD, bgcolor=None, border_color=None) -> ft.Container:
    """Glass-style card."""
    return ft.Container(
        content=content,
        bgcolor=bgcolor or C["surface"],
        border_radius=RADIUS_LARGE,
        padding=padding,
        border=ft.border.all(1, border_color or C["secondary"]),
    )


def section_title(text: str) -> ft.Text:
    return ft.Text(text, size=16, weight=ft.FontWeight.BOLD, color=C["primary"])


def label(text: str, dim: bool = False) -> ft.Text:
    return ft.Text(text, size=13,
                   color=C["text_dim"] if dim else C["text"])


def neon_button(text: str, on_click, width=None, bgcolor=None, color=None) -> ft.ElevatedButton:
    return ft.ElevatedButton(
        text=text,
        on_click=on_click,
        width=width,
        style=ft.ButtonStyle(
            bgcolor=bgcolor or C["primary"],
            color=color or "#0B0F19",
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MED),
            padding=ft.padding.symmetric(vertical=14, horizontal=20),
        ),
    )


def danger_button(text: str, on_click, width=None) -> ft.ElevatedButton:
    return neon_button(text, on_click, width=width,
                       bgcolor=C["error"], color="#FFFFFF")


def text_field(label_text: str, password: bool = False,
               hint: str = "", multiline: bool = False,
               on_change=None) -> ft.TextField:
    return ft.TextField(
        label=label_text,
        password=password,
        can_reveal_password=password,
        hint_text=hint,
        multiline=multiline,
        min_lines=1 if not multiline else 3,
        max_lines=1 if not multiline else 6,
        border_color=C["secondary"],
        focused_border_color=C["primary"],
        label_style=ft.TextStyle(color=C["text_dim"]),
        text_style=ft.TextStyle(color=C["text"]),
        bgcolor=C["bg"],
        border_radius=RADIUS_MED,
        on_change=on_change,
    )


def divider() -> ft.Divider:
    return ft.Divider(height=1, color=C["secondary"])


def toast(page: ft.Page, message: str, success: bool = True) -> None:
    color = C["primary"] if success else C["error"]
    icon  = ft.icons.CHECK_CIRCLE_ROUNDED if success else ft.icons.ERROR_ROUNDED
    page.show_snack_bar(
        ft.SnackBar(
            content=ft.Row([
                ft.Icon(icon, color=color, size=18),
                ft.Text(message, color=C["text"], size=13),
            ], spacing=8),
            bgcolor=C["surface"],
            duration=2500,
        )
    )
    page.update()
