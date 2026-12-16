"""A posting that does not fit: the verdict and its gaps.

A first cut so the dashboard has somewhere to send ``enter``; the matches
with their citations come next (plan, Task 11).
"""

from __future__ import annotations

from typing import ClassVar

from rich.markup import escape
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.screen import Screen
from textual.widgets import Static

from lazyapply_core.domain import Job
from lazyapply_core.tui.job_look import status_markup
from lazyapply_core.tui.session import Session, open_posting
from lazyapply_core.tui.theme import PALETTE


class FitResultScreen(Screen[None]):
    DEFAULT_CSS = """
    FitResultScreen { background: $c-background; padding: 1 2; }
    #fit { padding: 1 2; border: round $c-bars; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "back", show=False),
        Binding("l", "posting", show=False),
    ]

    def __init__(self, session: Session, job: Job) -> None:
        super().__init__()
        self._session = session
        self._job = job

    def compose(self) -> ComposeResult:
        title = escape(self._job.title or "this posting")
        lines = [f"[b {PALETTE['role']}]{title}[/]   {status_markup(self._job, None)}", ""]
        lines += [f"[{PALETTE['bullet']}]•[/] {escape(gap)}" for gap in self._job.gaps]
        lines += ["", f"[{PALETTE['muted']}]l open posting   esc back[/]"]
        yield Static("\n".join(lines), id="fit")

    def action_posting(self) -> None:
        open_posting(self, self._job, self._session.opener)

    def action_back(self) -> None:
        self.app.pop_screen()
