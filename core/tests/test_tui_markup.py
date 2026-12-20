"""Pasted and generated text is shown as written, never read as markup."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from textual.screen import Screen
from textual.widgets import Static

from dashboard_fixtures import STRONG, Harness
from lazyapply_core.domain import Job, JobState, RequirementKind
from lazyapply_core.domain.fit import MatchStatus, RequirementMatch
from lazyapply_core.domain.job import JobMatch
from lazyapply_core.domain.role import Requirement, RequirementCategory
from lazyapply_core.jobs.states import advance
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.failed import FailedScreen
from lazyapply_core.tui.fit_result import FitResultScreen
from lazyapply_core.tui.posting_view import PostingView
from tui_fixtures import drive

NASTY = "[Remote] Senior [React] [A=[b] [R @click=app.quit] [/] :smile: engineer"
"""Brackets a posting really has, one that closed the app, one that became a
clickable action, and an emoji code."""


def _packed(text: str) -> str:
    """Without spaces and box borders, so a wrapped line still matches."""
    return "".join(text.replace("│", "").split())


def _screens(harness: Harness, job: Job) -> dict[str, Screen[Any]]:
    failed = advance(advance(job, JobState.RUNNING), JobState.FAILED, title=NASTY, error=NASTY)
    unmet = JobMatch(
        requirement=Requirement(
            id="r",
            text=NASTY,
            kind=RequirementKind.MUST_HAVE,
            category=RequirementCategory.SKILL,
        ),
        match=RequirementMatch(requirement_id="r", status=MatchStatus.NONE, rationale=NASTY),
    )
    skipped = advance(
        advance(job, JobState.RUNNING), JobState.DOESNT_FIT, title=NASTY, matches=(unmet,)
    )

    return {
        "posting": PostingView(job, NASTY, harness.opener),
        "failed": FailedScreen(harness.session, failed, harness.app.queue),
        "fit": FitResultScreen(harness.session, skipped, harness.app.queue),
        "confirm": Confirm(NASTY),
    }


@pytest.mark.parametrize("name", ["posting", "failed", "fit", "confirm"])
def test_brackets_are_shown_as_written(seeded_cache: Path, name: str) -> None:
    """Catches Rich's ``escape`` handed to a Textual widget: Textual also reads
    tags that start with a capital, so "[Remote]" vanished, "[A=[b]" closed
    the app, and pasted text could carry a live click action."""
    harness = Harness(seeded_cache)
    harness.app.queue.paused_reason = "test"
    screen = _screens(harness, harness.add(STRONG))[name]

    async def scenario() -> None:
        async with harness.app.run_test(size=(200, 50)) as pilot:
            await harness.app.push_screen(screen)
            await pilot.pause()
            drawn = "".join(
                segment.text
                for widget in screen.query(Static)
                for strip in widget.render_lines(widget.outer_size.region)
                for segment in strip
            )
            assert _packed(NASTY) in _packed(drawn)

    drive(scenario)


def test_there_is_no_command_palette(seeded_cache: Path) -> None:
    """Catches Textual's default palette left on: its theme picker offers
    themes without this app's colours, and choosing one closed the app."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await pilot.press("ctrl+p")
            await pilot.pause()
            assert harness.dashboard() is harness.app.screen

    drive(scenario)
