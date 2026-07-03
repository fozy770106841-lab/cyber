"""Base class for all mobile views."""
import flet as ft
from core.app_settings import AppSettings


class BaseView:
    def __init__(self, page: ft.Page, settings: AppSettings, navigate):
        self.page     = page
        self.settings = settings
        self.navigate = navigate

    def build(self) -> ft.Control:
        raise NotImplementedError

    def _scrollable(self, *controls) -> ft.Column:
        return ft.Column(
            controls=list(controls),
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            spacing=12,
        )
