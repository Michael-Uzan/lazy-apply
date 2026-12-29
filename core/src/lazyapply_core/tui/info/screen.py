"""The Info tab. It asks nothing and changes nothing, so its only keys are the app's."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Static

from lazyapply_core.tui.tabs.bar import TabBar
from lazyapply_core.tui.tabs.names import Tab

KEYS = "0-5 tabs   ↑↓ scroll   q quit"


class InfoScreen(Screen[None]):
    DEFAULT_CSS = """
    InfoScreen { background: $c-background; padding: 1 2; }
    #page { height: 1fr; padding: 1 2; border: round $c-bars; }
    #keys { height: auto; background: $c-bars; color: $c-muted; padding: 1 2; margin-top: 1; }
    """

    def compose(self) -> ComposeResult:
        yield TabBar(Tab.INFO)
        with VerticalScroll(id="page"):
            yield Static("HOW IT WORKS")
        yield Static(KEYS, id="keys")
