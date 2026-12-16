"""The Textual application: one theme, one session, the dashboard first."""

from __future__ import annotations

from textual.app import App

from lazyapply_core.tui.dashboard import DashboardScreen
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.theme import AURORA


class LazyApplyApp(App[None]):
    TITLE = "lazy apply"

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.session = session
        self.register_theme(AURORA)
        self.theme = AURORA.name

    def on_mount(self) -> None:
        self.push_screen(DashboardScreen(self.session))
