"""Mobile Dashboard."""
import threading
import flet as ft
from mobile_ui.views.base import BaseView
from mobile_ui.components.widgets import card, section_title, label, neon_button
from mobile_ui.theme import COLORS as C, PAD

_TIPS = [
    "Lock with the padlock icon anytime.",
    "Breach Check never sends passwords over the network.",
    "Use passphrases — easier to remember, harder to crack.",
    "Shred files after encrypting them.",
]

_STAT_META = [
    ("total",      "🔑", "Entries",    C["primary"]),
    ("weak",       "⚠️",  "Weak",       "#EF4444"),
    ("duplicates", "🔁", "Duplicates", "#F97316"),
    ("favorites",  "⭐", "Favourites", "#FBBF24"),
    ("categories", "🏷️", "Categories", "#60A5FA"),
    ("trash",      "🗑️", "Trash",      "#94A3B8"),
]


class DashboardView(BaseView):
    def build(self) -> ft.Control:
        self._stat_texts = {}

        # Security Score
        self._score_txt = ft.Text("—", size=36, weight=ft.FontWeight.BOLD,
                                   color=C["primary"])
        self._score_bar = ft.ProgressBar(value=0, color=C["primary"],
                                          bgcolor="#1E293B")
        self._grade_txt = ft.Text("", size=12, color=C["text_dim"])

        score_card = card(
            ft.Column([
                ft.Row([
                    ft.Column([
                        self._score_txt,
                        self._grade_txt,
                    ], spacing=2),
                    ft.Container(expand=True),
                    ft.Column([
                        ft.Text("Security Score", size=11,
                                color=C["text_dim"],
                                weight=ft.FontWeight.BOLD),
                        self._score_bar,
                        ft.Text("Unlock Vault to calculate",
                                size=10, color=C["text_dim"]),
                    ], spacing=4, expand=True),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ])
        )

        # Stat grid
        stat_cells = []
        for key, icon, lbl, color in _STAT_META:
            num = ft.Text("—", size=22, weight=ft.FontWeight.BOLD, color=color)
            self._stat_texts[key] = num
            cell = ft.Container(
                content=ft.Column([
                    ft.Text(icon, size=20),
                    num,
                    ft.Text(lbl, size=10, color=C["text_dim"]),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                   spacing=2),
                bgcolor=C["surface"],
                border_radius=16,
                border=ft.border.all(1, C["secondary"]),
                padding=12,
                expand=True,
                alignment=ft.alignment.center,
            )
            stat_cells.append(cell)

        stats_grid = ft.Column([
            ft.Row(stat_cells[:3], spacing=8),
            ft.Row(stat_cells[3:], spacing=8),
        ], spacing=8)

        # Quick Actions
        qa_buttons = []
        actions = [
            ("🔐 Open Vault",         "vault"),
            ("🎲 Generate Password",  "passwords"),
            ("🔤 Cipher Workbench",   "cipher"),
            ("📁 Encrypt a File",     "files"),
            ("📝 Encrypted Notes",    "notes"),
        ]
        for text, key in actions:
            qa_buttons.append(
                ft.TextButton(
                    content=ft.Row([
                        ft.Text(text, size=13, color=C["text"]),
                        ft.Container(expand=True),
                        ft.Icon(ft.icons.CHEVRON_RIGHT_ROUNDED,
                                color=C["text_dim"], size=16),
                    ]),
                    on_click=lambda e, k=key: self.navigate(k),
                    style=ft.ButtonStyle(
                        bgcolor=C["bg"],
                        shape=ft.RoundedRectangleBorder(radius=12),
                        padding=ft.padding.symmetric(horizontal=12, vertical=10),
                    ),
                )
            )

        qa_card = card(
            ft.Column([
                section_title("⚡  Quick Actions"),
                ft.Column(qa_buttons, spacing=4),
            ], spacing=10)
        )

        # Tip
        self._tip_txt = ft.Text(_TIPS[0], size=12, color=C["text_dim"],
                                 italic=True)
        tip_card = card(
            ft.Row([
                ft.Icon(ft.icons.LIGHTBULB_ROUNDED,
                        color=C["primary"], size=18),
                self._tip_txt,
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)
        )

        # Refresh
        refresh_btn = neon_button(
            "⟳  Refresh Stats",
            on_click=lambda e: self._refresh(),
            width=160,
        )

        view = ft.Container(
            content=self._scrollable(
                ft.Container(
                    content=ft.Column([
                        ft.Text("🏠  Dashboard",
                                size=20, weight=ft.FontWeight.BOLD,
                                color=C["primary"]),
                        ft.Text("Your security at a glance",
                                size=12, color=C["text_dim"]),
                    ], spacing=2),
                    padding=ft.padding.only(left=PAD, right=PAD,
                                            top=PAD, bottom=4),
                ),
                ft.Container(content=score_card, padding=ft.padding.symmetric(horizontal=PAD)),
                ft.Container(content=stats_grid, padding=ft.padding.symmetric(horizontal=PAD)),
                ft.Container(content=qa_card, padding=ft.padding.symmetric(horizontal=PAD)),
                ft.Container(content=tip_card, padding=ft.padding.symmetric(horizontal=PAD)),
                ft.Container(
                    content=refresh_btn,
                    padding=ft.padding.symmetric(horizontal=PAD),
                    alignment=ft.alignment.center,
                ),
                ft.Container(height=PAD),
            ),
            expand=True,
        )
        # Auto-refresh
        self._refresh()
        return view

    def _refresh(self):
        def _worker():
            try:
                from core.database import VaultManager
                v = VaultManager()
                if not v._unlocked:
                    return
                stats = v.get_vault_stats()
                score = v.get_security_score()
                self.page.run_thread(lambda: self._apply(stats, score))
            except Exception:
                pass
        threading.Thread(target=_worker, daemon=True).start()

    def _apply(self, stats, score):
        try:
            for key, txt in self._stat_texts.items():
                txt.value = str(stats.get(key, 0))
            s = score.get("score", 0)
            g = score.get("grade", "—")
            self._score_txt.value = str(s)
            self._grade_txt.value = g
            self._score_bar.value = s / 100
            self.page.update()
        except Exception:
            pass
