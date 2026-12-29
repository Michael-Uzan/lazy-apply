"""A job that failed: why, and one key to try again.

A screen rather than a notice, because the reason is the thing to act on --
log in, start Qdrant, fix a file -- and a toast is gone before that is done.
The sentence is ``run_job``'s own; nothing here interprets it.
"""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Static

from lazyapply_core.domain import Job
from lazyapply_core.tui.fit_look import title_line
from lazyapply_core.tui.queue import QueueRunner
from lazyapply_core.tui.session import Session, open_posting
from lazyapply_core.tui.tabs.bar import TabBar
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.tabs.steps import hold_reason
from lazyapply_core.tui.theme import styled


class FailedScreen(Screen[None]):
    DEFAULT_CSS = """
    FailedScreen { background: $c-background; padding: 1 2; }
    #bar { height: auto; background: $c-bars; padding: 1 2; margin-bottom: 1; }
    #why { height: 1fr; padding: 1 2; border: round $c-bars; border-title-color: $c-muted; }
    #keys { height: auto; background: $c-bars; color: $c-muted; padding: 1 2; margin-top: 1; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("r", "retry", show=False),
        Binding("l", "posting", show=False),
        Binding("escape", "back", show=False),
    ]

    def __init__(self, session: Session, job: Job, queue: QueueRunner) -> None:
        super().__init__()
        self._session = session
        self._job = job
        self._queue = queue

    def use(self, session: Session) -> None:
        """Files reloaded or settings changed while this was open, maybe under another tab."""
        self._session = session

    def compose(self) -> ComposeResult:
        yield TabBar(Tab.DASHBOARD)
        yield Static(styled(title_line(self._job)), id="bar")
        with VerticalScroll(id="why") as why:
            why.border_title = "what went wrong"
            yield Static(self._job.error or "no reason was kept", id="error", markup=False)
        yield Static("0-5 tabs   r retry   l open posting   esc back", id="keys")

    def action_retry(self) -> None:
        if self._queue.retry(self._job.job_id):
            self.app.pop_screen()
        elif reason := hold_reason(self._session):
            self.notify(reason, markup=False)

    def action_posting(self) -> None:
        open_posting(self, self._job, self._session.opener)

    def action_back(self) -> None:
        self.app.pop_screen()
