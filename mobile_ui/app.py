"""
mobile_ui/app.py
=================
Flet mobile frontend for CipherMaster Pro.
Run standalone: flet run mobile_ui/app.py
Build APK:      flet build apk
"""

import flet as ft

from core.app_settings import AppSettings
from mobile_ui.theme import COLORS as C, PAD, RADIUS_MED, RADIUS_LARGE
from mobile_ui.views.dashboard  import DashboardView
from mobile_ui.views.vault      import VaultView
from mobile_ui.views.cipher     import CipherView
from mobile_ui.views.password_gen import PasswordGenView
from mobile_ui.views.notes      import NotesView
from mobile_ui.views.file_crypto import FileCryptoView
from mobile_ui.views.settings   import SettingsView


NAV_TABS = [
    ("🏠", "dashboard",   DashboardView),
    ("🔐", "vault",       VaultView),
    ("🔤", "cipher",      CipherView),
    ("📁", "files",       FileCryptoView),
    ("📝", "notes",       NotesView),
    ("🎲", "passwords",   PasswordGenView),
    ("⚙️", "settings",    SettingsView),
]


def run_mobile_app():
    ft.app(target=_main, assets_dir="assets")


def _main(page: ft.Page):
    settings = AppSettings()

    # ── Page setup ──────────────────────────────────────────────────────
    page.title          = "CipherMaster Pro"
    page.theme_mode     = ft.ThemeMode.DARK
    page.bgcolor        = C["bg"]
    page.padding        = 0
    page.window_width   = 390
    page.window_height  = 844
    page.fonts          = {"Segoe UI": "fonts/SegoeUI.ttf"}
    page.theme           = ft.Theme(color_scheme_seed=C["primary"])

    # ── State ───────────────────────────────────────────────────────────
    current_tab   = [0]
    built_views   = {}

    # ── Helpers ─────────────────────────────────────────────────────────
    def get_view(idx: int) -> ft.Control:
        if idx not in built_views:
            _, key, ViewClass = NAV_TABS[idx]
            built_views[idx] = ViewClass(
                page=page, settings=settings, navigate=navigate
            )
        return built_views[idx].build()

    def navigate(key: str) -> None:
        for i, (_, k, _) in enumerate(NAV_TABS):
            if k == key:
                switch_tab(i)
                return

    # ── Bottom nav bar ──────────────────────────────────────────────────
    nav_icons = []

    def switch_tab(idx: int):
        current_tab[0] = idx
        content_area.content = get_view(idx)
        # Update nav icon colours
        for i, icon_ctrl in enumerate(nav_icons):
            icon_ctrl.icon_color = C["primary"] if i == idx else C["text_dim"]
        page.update()

    for i, (icon, key, _) in enumerate(NAV_TABS):
        btn = ft.IconButton(
            icon=_emoji_to_icon(icon),
            icon_color=C["primary"] if i == 0 else C["text_dim"],
            icon_size=24,
            on_click=lambda e, idx=i: switch_tab(idx),
            style=ft.ButtonStyle(padding=ft.padding.all(8)),
        )
        nav_icons.append(btn)

    bottom_nav = ft.Container(
        content=ft.Row(
            controls=nav_icons,
            alignment=ft.MainAxisAlignment.SPACE_AROUND,
        ),
        bgcolor=C["surface"],
        padding=ft.padding.symmetric(vertical=8),
        border=ft.border.only(top=ft.BorderSide(1, C["secondary"])),
    )

    # ── Header ──────────────────────────────────────────────────────────
    header = ft.Container(
        content=ft.Row(
            controls=[
                ft.Text(
                    "🔒 CipherMaster",
                    size=18, weight=ft.FontWeight.BOLD,
                    color=C["primary"],
                ),
                ft.Container(expand=True),
                ft.Text("Pro", size=12, color=C["text_dim"]),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        bgcolor=C["surface"],
        padding=ft.padding.symmetric(horizontal=PAD, vertical=12),
        border=ft.border.only(bottom=ft.BorderSide(1, C["secondary"])),
    )

    # ── Content area ────────────────────────────────────────────────────
    content_area = ft.Container(
        content=get_view(0),
        expand=True,
        bgcolor=C["bg"],
    )

    # ── Root layout ─────────────────────────────────────────────────────
    page.add(
        ft.Column(
            controls=[
                header,
                content_area,
                bottom_nav,
            ],
            spacing=0,
            expand=True,
        )
    )
    page.update()


def _emoji_to_icon(emoji: str) -> str:
    """Map emoji to Flet icon names."""
    mapping = {
        "🏠": ft.icons.HOME_ROUNDED,
        "🔐": ft.icons.LOCK_ROUNDED,
        "🔤": ft.icons.TRANSLATE_ROUNDED,
        "📁": ft.icons.FOLDER_ROUNDED,
        "📝": ft.icons.NOTE_ROUNDED,
        "🎲": ft.icons.CASINO_ROUNDED,
        "⚙️": ft.icons.SETTINGS_ROUNDED,
    }
    return mapping.get(emoji, ft.icons.CIRCLE)
