"""A posting that does not fit: the verdict, the gaps, and what did match.

Read-only, and read from the job alone. Running ``check_fit`` again looked
free because judgments are cached, but every open would cost an embedding
call, and after an edit to the evidence a model call that could disagree with
the verdict above it. The matches shown are the ones the verdict came from.

``r`` puts the posting back in the queue, to be judged against the thresholds
in force now. The judgments come from the cache, so that costs no model call
unless the posting now fits and gets a CV.
"""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Static

from lazyapply_core.domain import Job
from lazyapply_core.tui.fit_look import matches_view, summary_line, title_line
from lazyapply_core.tui.queue import QueueRunner
from lazyapply_core.tui.session import Session, open_posting
from lazyapply_core.tui.tabs.bar import TabBar
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.tabs.steps import hold_reason
from lazyapply_core.tui.theme import styled


class FitResultScreen(Screen[None]):
    DEFAULT_CSS = """
    FitResultScreen { background: $c-background; padding: 1 2; }
    #bar { height: auto; background: $c-bars; padding: 1 2; margin-bottom: 1; }
    #result { height: 1fr; padding: 1 2; border: round $c-bars; border-title-color: $c-muted; }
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
        yield Static(styled(f"{title_line(self._job)}\n{summary_line(self._job)}"), id="bar")
        with VerticalScroll(id="result") as result:
            result.border_title = "what the posting asks for"
            yield Static(matches_view(self._job, self._session.evidence), id="matches")
        yield Static("0-5 tabs   ↑↓ scroll   r try again   l open posting   esc back", id="keys")

    def on_mount(self) -> None:
        self.query_one("#result").focus()

    def action_retry(self) -> None:
        if self._queue.retry(self._job.job_id):
            self.app.pop_screen()
        elif reason := hold_reason(self._session):
            self.notify(reason, markup=False)

    def action_posting(self) -> None:
        open_posting(self, self._job, self._session.opener)

    def action_back(self) -> None:
        self.app.pop_screen()
