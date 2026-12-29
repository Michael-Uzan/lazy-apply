"""Builders for the review screen tests: a READY job, its screen and the app.

Shared by ``test_tui_review.py`` and ``test_tui_stale_cv.py``; imported by
bare module name, like every cross-file fixture here.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from lazyapply_core.domain import Job, JobState, Mode, Move
from lazyapply_core.jobs.run import run_job
from lazyapply_core.jobs.states import advance
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.review.rows import RowKind
from lazyapply_core.tui.review.screen import ReviewScreen
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.tabs.names import Tab
from service_fixtures import EXAMPLE
from tui_fixtures import RecordingOpener, make_session

NOW = datetime(2026, 12, 16, 20, 53)
LINK = "https://www.linkedin.com/jobs/view/4012345678/"


def ready_job(session: Session, url: str | None = None, positions: int | None = None) -> Job:
    """A posting run to READY. ``positions`` caps the jobs on its CV, which makes it another CV
    than the one the same posting gives without it."""
    deps = session.deps
    if positions is not None:
        limits = deps.limits.model_copy(update={"max_positions": positions})
        deps = replace(deps, limits=limits)
    posting = (EXAMPLE / "roles" / "strong-match.txt").read_text()
    job = session.jobs.add(
        posting, profile_id=session.profile.profile_id, mode=Mode.DEEP, now=NOW, url=url
    )
    done = run_job(
        advance(job, JobState.RUNNING),
        posting,
        profile=session.profile,
        evidence=session.evidence,
        deps=deps,
        top_k=session.top_k,
        out_dir=session.out_dir,
        now=NOW,
    )
    session.jobs.save(done)
    assert done.state is JobState.READY

    return done


def offering(screen: ReviewScreen, move: Move) -> str:
    """The first bullet that offers ``move``."""
    for row in screen.rows:
        item = screen.target_for(row)
        if row.kind is RowKind.BULLET and item is not None and move in item.moves:
            return row.spec
    raise AssertionError(f"no bullet offers {move}")


class Harness:
    """A session with a READY job, and helpers to read the screen."""

    def __init__(self, cache: Path, url: str | None = None, data: Path = EXAMPLE) -> None:
        self.opener = RecordingOpener()
        self.session = make_session(cache, opener=self.opener, data=data)
        self.job = ready_job(self.session, url)
        self.app = LazyApplyApp(self.session)

    @property
    def screen(self) -> ReviewScreen:
        """The app's Review tab."""
        screen = self.app.tabs[Tab.REVIEW]
        assert isinstance(screen, ReviewScreen)

        return screen

    async def open(self, pilot: Any, job: Job | None = None) -> None:
        """Go to Review with ``job``'s CV, or the harness's own."""
        self.app.open_review(job or self.job)
        await pilot.pause()

    def bar(self) -> str:
        return self.screen.bar_text()

    def first_bullet_offering(self, move: Move) -> str:
        return offering(self.screen, move)


async def settle(harness: Harness, pilot: Any) -> None:
    """Until no revision and no job is running, and the screens caught up."""
    for _ in range(1000):
        await pilot.pause(0.02)
        if not harness.app.queue.busy and not harness.app.reviser.running:
            await pilot.pause()
            return
    raise AssertionError("the app never went idle")
