"""The first screen. A placeholder listing job titles until the queue lands."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Static

from lazyapply_core.tui.session import Session


class DashboardScreen(Screen[None]):
    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

    def compose(self) -> ComposeResult:
        jobs = self._session.jobs.jobs(self._session.profile.profile_id)
        lines = [f"lazy apply · {self._session.profile.name}", ""]
        lines += [job.title or job.job_id for job in jobs] or ["no postings yet"]
        yield Static("\n".join(lines), id="placeholder")
