"""Builders for the dashboard tests: a running app over the fakes, and a
stand-in for ``run_job`` that records the order jobs start in.

Shared by ``test_tui_dashboard.py`` and ``test_tui_links.py``; imported by
bare module name, like every cross-file fixture here.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from textual.widgets import Input, TextArea

from lazyapply_core.domain import Job, Mode
from lazyapply_core.jobs import run as jobs_run
from lazyapply_core.jobs.run import UsageLimitReached
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.dashboard import DashboardScreen
from service_fixtures import EXAMPLE
from tui_fixtures import RecordingOpener, make_session

NOW = datetime(2026, 12, 16, 20, 53)
STRONG = (EXAMPLE / "roles" / "strong-match.txt").read_text()
BAD = (EXAMPLE / "roles" / "bad-match.txt").read_text()
LINK = "https://www.linkedin.com/jobs/view/4012345678/"


class Harness:
    def __init__(self, cache: Path) -> None:
        self.opener = RecordingOpener()
        self.session = make_session(cache, opener=self.opener)
        self.app = LazyApplyApp(self.session)

    def add(self, posting: str, mode: Mode = Mode.DEEP, url: str | None = None) -> Job:
        return self.session.jobs.add(
            posting, profile_id=self.session.profile.profile_id, mode=mode, now=NOW, url=url
        )

    def job(self, job_id: str) -> Job:
        found = self.session.jobs.get(job_id)
        assert found is not None

        return found

    def dashboard(self) -> DashboardScreen:
        screen = self.app.screen
        assert isinstance(screen, DashboardScreen)

        return screen

    async def settle(self, pilot: Any) -> None:
        """Until the queue is idle: a finished worker may start another."""
        for _ in range(50):
            await self.app.workers.wait_for_complete()
            await pilot.pause()
            if not self.app.queue.busy:
                return
        raise AssertionError("the queue never went idle")


class Recorder:
    """Stands in for ``run_job``: records order and overlap, then delegates."""

    def __init__(self, fail_first: int = 0) -> None:
        self.started: list[str] = []
        self.overlap = 0
        self._running = 0
        self._lock = threading.Lock()
        self._fail_first = fail_first

    def __call__(self, job: Job, posting: str, **kwargs: Any) -> Job:
        with self._lock:
            self.started.append(job.job_id)
            self._running += 1
            self.overlap = max(self.overlap, self._running)
            failing = len(self.started) <= self._fail_first
        try:
            if failing:
                raise UsageLimitReached("claude: usage limit reached")
            real: Callable[..., Job] = jobs_run.run_job
            return real(job, posting, **kwargs)
        finally:
            with self._lock:
                self._running -= 1


async def paste(pilot: Any, text: str, link: str | None = None) -> None:
    await pilot.press("n")
    await pilot.pause()
    pilot.app.screen.query_one(TextArea).text = text
    await pilot.pause()
    if link is not None:
        pilot.app.screen.query_one(Input).value = link
    await pilot.press("ctrl+s")
    await pilot.pause()


class Held:
    """Stands in for ``run_job``: holds the job mid-run until released."""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def __call__(self, job: Job, posting: str, **kwargs: Any) -> Job:
        self.started.set()
        self.release.wait(5)
        real: Callable[..., Job] = jobs_run.run_job
        return real(job, posting, **kwargs)

    async def wait_started(self, pilot: Any) -> None:
        for _ in range(100):
            await pilot.pause()
            if self.started.is_set():
                return
        raise AssertionError("the job never started")
