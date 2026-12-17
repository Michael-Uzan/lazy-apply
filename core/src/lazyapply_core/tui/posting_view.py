"""A posting that has run, shown and nothing more.

Not the paste box with its fields made read-only: a read-only editor still
takes focus and shows a cursor, which invites typing into text that cannot
change. The CV and the verdict were made from exactly this text, so the view
is plain text in a scrolling pane -- arrows scroll it, ``l`` opens the link,
``esc`` closes it.
"""

from __future__ import annotations

from typing import ClassVar

from rich.markup import escape
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from lazyapply_core.domain import Job
from lazyapply_core.tui.paste import MODE_WORDS
from lazyapply_core.tui.session import Opener, open_posting
from lazyapply_core.tui.theme import PALETTE, styled


class PostingView(ModalScreen[None]):
    DEFAULT_CSS = """
    PostingView { align: center middle; }
    #view-box {
        width: 90%; height: 80%; padding: 1 2;
        border: round $c-accent; background: $c-side-panel;
    }
    #view-text { height: 1fr; margin: 1 0; padding: 0 1; background: $c-background; }
    #view-mode, #view-link, #view-keys { height: auto; }
    #view-keys { color: $c-muted; margin-top: 1; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "close", show=False),
        Binding("l", "posting", show=False),
    ]

    def __init__(self, job: Job, posting: str, opener: Opener) -> None:
        super().__init__()
        self._job = job
        self._posting = posting
        self._opener = opener

    def compose(self) -> ComposeResult:
        mode = f"mode: [b {PALETTE['accent']}]{MODE_WORDS[self._job.mode]}[/]"
        link = (
            f"[{PALETTE['link']}]↗ {escape(self._job.url)}[/]"
            if self._job.url
            else f"[{PALETTE['muted']}]no link saved[/]"
        )
        keys = (
            "↑↓ scroll   l open posting   esc close" if self._job.url else "↑↓ scroll   esc close"
        )
        with Vertical(id="view-box") as box:
            box.border_title = "the posting (it has run, so it can only be read)"
            yield Static(mode, id="view-mode")
            with VerticalScroll(id="view-text"):
                yield Static(self._posting, id="view-posting", markup=False)
            yield Static(styled(link), id="view-link")
            yield Static(keys, id="view-keys")

    def on_mount(self) -> None:
        self.query_one("#view-text").focus()

    def shown_text(self) -> str:
        """The posting as displayed. What the tests read."""
        return self._posting

    def action_posting(self) -> None:
        open_posting(self, self._job, self._opener)

    def action_close(self) -> None:
        self.dismiss(None)
