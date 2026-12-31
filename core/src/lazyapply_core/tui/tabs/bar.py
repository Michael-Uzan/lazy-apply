"""The bar itself: six cells, on top of every full screen.

Each screen carries its own bar, because Textual shows one screen at a time and a widget lives in
one of them. So no bar decides anything: the app works out the cells once and gives every bar the
same ones (``LazyApplyApp.refresh_bars``), and a bar only knows which tab it stands in. A screen
opened inside a tab, such as a posting that failed, has the bar of that tab.

A bar that was just made has nothing to show yet and asks with ``Ready``. A click is the same
action as the number, so the two cannot come to differ.
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.events import Resize
from textual.message import Message
from textual.widgets import Static

from lazyapply_core.tui.tabs.bar_look import (
    ARROW,
    LINE,
    TALL_ARROW,
    WIDE_FROM,
    Cell,
    bar_width,
    cell_markup,
)
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.theme import styled


class TypingChanged(Message):
    """A form holds something else than a moment ago; the app looks at the dots again."""


class TabCell(Static):
    """One tab's name and what is in it."""

    def __init__(self, tab: Tab) -> None:
        super().__init__(id=f"tab-{tab}", classes="cell")
        self.tab = tab

    async def on_click(self) -> None:
        await self.run_action(f"app.tab('{self.tab}')")


class TabBar(Horizontal, can_focus=False):
    DEFAULT_CSS = """
    TabBar { height: 1; margin-bottom: 1; background: $c-bars; }
    TabBar > * { width: auto; }
    TabBar > .between { color: $c-muted; }
    TabBar.roomy > .between { padding: 0 1; }
    TabBar > .gap { width: 1fr; }
    TabBar > .open { background: $c-selection; }
    TabBar.wide { height: 3; }
    TabBar.wide > * { padding-top: 1; }
    TabBar.wide > .open { padding-top: 0; border-top: wide $c-accent; }
    """

    class Ready(Message):
        """This bar is on screen and has no cells yet."""

        def __init__(self, bar: TabBar) -> None:
            super().__init__()
            self.bar = bar

    def __init__(self, tab: Tab) -> None:
        super().__init__()
        self._tab = tab
        self._cells: tuple[Cell, ...] = ()

    def compose(self) -> ComposeResult:
        for tab in (*(each for each in Tab if each is not Tab.INFO), Tab.INFO):
            if tab is Tab.INFO:
                yield Static(classes="gap")
                yield Static(f"{LINE}\n{LINE}", classes="between")
            elif tab is not Tab.SETTINGS:
                yield Static(ARROW, classes="between arrow")
            cell = TabCell(tab)
            cell.set_class(tab is self._tab, "open")
            yield cell

    def on_mount(self) -> None:
        self.post_message(self.Ready(self))

    def on_resize(self, event: Resize) -> None:
        self._draw()

    def show(self, cells: tuple[Cell, ...]) -> None:
        self._cells = cells
        self._draw()

    def plain(self) -> str:
        """The bar as text. What the tests read."""
        return "  ".join(str(cell.render()) for cell in self.query(TabCell))

    def _draw(self) -> None:
        width = self.app.size.width
        wide = width >= WIDE_FROM
        self.set_class(wide, "wide")
        beside = 2 * (len(self._cells) - 1)
        fits = bar_width(self._cells, wide=False) + beside <= self.size.width
        self.set_class(not wide and fits, "roomy")
        for arrow in self.query(".arrow").results(Static):
            arrow.update(TALL_ARROW if wide else ARROW)
        for cell in self._cells:
            markup = cell_markup(cell, open_tab=cell.tab is self._tab, wide=wide)
            self.query_one(f"#tab-{cell.tab}", TabCell).update(styled(markup))
