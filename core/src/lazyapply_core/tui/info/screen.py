"""The Info tab: how the tool works, on one page that scrolls.

It asks nothing and changes nothing. One thing on it can change, the limits a verdict needs, so
that paragraph is written again when the settings are. ``g`` opens the picture guide to the
Voyage key here whether the key is missing or not, unlike on Settings: the page names it always.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Static

from lazyapply_core.tui.info import words
from lazyapply_core.tui.key_panel import GUIDE_URL, guide_link
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.tabs.bar import TabBar
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.theme import PALETTE, styled

KEYS = f"0-5 tabs   ↑↓ scroll   [b {PALETTE['accent']}]g key guide[/]   q quit"
"""The guide stands out here too: the page scrolls, and this line always shows."""


class InfoScreen(Screen[None]):
    DEFAULT_CSS = """
    InfoScreen { background: $c-background; padding: 1 2; }
    InfoScreen #page {
        height: 1fr; padding: 1; border: round $c-bars; scrollbar-size-vertical: 1;
    }
    InfoScreen #page Static { height: auto; }
    InfoScreen .head { color: $c-warning; text-style: bold; margin-top: 1; }
    InfoScreen .head.first { margin-top: 0; }
    InfoScreen .text { margin-left: 1; max-width: 100; }
    InfoScreen .quiet { color: $c-muted; }
    InfoScreen .pair { height: auto; margin-left: 1; max-width: 110; }
    InfoScreen .pair .said { width: 1fr; }
    InfoScreen .step, InfoScreen .voyage, InfoScreen .question { margin: 0 0 1 1; }
    InfoScreen .way .name { width: 24; }
    InfoScreen .way .between { width: 3; color: $c-accent; }
    InfoScreen .step .name { width: 14; }
    InfoScreen .voyage .name { width: 18; }
    InfoScreen #changing { margin: 0 0 1 1; }
    InfoScreen #changed { margin: 1 0 0 1; }
    InfoScreen .pair.change { margin-left: 3; }
    InfoScreen .change .name { width: 20; }
    InfoScreen .question .name { width: 34; max-width: 45%; padding-right: 2; }
    InfoScreen #guide { width: auto; margin: 1 0 1 1; }
    InfoScreen #sample { width: auto; margin-left: 1; text-wrap: nowrap; }
    InfoScreen #keys {
        height: auto; background: $c-bars; color: $c-muted; padding: 1 2; margin-top: 1;
    }
    """

    BINDINGS: ClassVar[list[BindingType]] = [Binding("g", "guide", show=False)]

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

    def compose(self) -> ComposeResult:
        yield TabBar(Tab.INFO)
        with VerticalScroll(id="page"):
            yield Static("HOW IT WORKS", classes="head first")
            yield from _pairs(words.HOW, "way", between=words.ARROW)
            yield Static("THE STEPS", classes="head")
            yield from _pairs(words.steps(), "step")
            yield Static("HOW IT DECIDES", classes="head")
            yield Static(self._deciding(), id="deciding", classes="text")
            yield Static("CHANGING THE CV", classes="head")
            yield Static(words.CHANGING, id="changing", classes="text")
            yield from _pairs(words.changes(), "change")
            yield Static(words.CHANGED, id="changed", classes="text")
            yield Static("WHAT THE CV LOOKS LIKE", classes="head")
            yield Static(words.SAMPLE_IS, classes="text quiet")
            yield Static("\n".join(words.SAMPLE), id="sample", markup=False)
            yield Static(words.SAMPLE_FROM, classes="text")
            yield Static("GETTING STARTED: YOUR VOYAGE KEY", classes="head")
            yield Static(styled(guide_link("guide")), id="guide")
            yield from _pairs(words.voyage(), "voyage")
            yield Static("QUESTIONS", classes="head")
            yield from _pairs(words.questions(), "question")
        yield Static(styled(KEYS), id="keys")

    def use(self, session: Session) -> None:
        """Work with ``session`` from now on. A page never opened is written when it is."""
        self._session = session
        for text in self.query("#deciding").results(Static):
            text.update(self._deciding())

    def action_guide(self) -> None:
        self._session.opener.url(GUIDE_URL)

    def _deciding(self) -> Text:
        return styled(words.deciding(self._session.settings.thresholds))


def _pairs(pairs: Iterable[tuple[str, str]], kind: str, *, between: str = "") -> ComposeResult:
    """Each name with its text beside it, so the text wraps under itself."""
    for name, said in pairs:
        with Horizontal(classes=f"pair {kind}"):
            yield Static(styled(name), classes="name")
            if between:
                yield Static(between, classes="between")
            yield Static(styled(said), classes="said")
