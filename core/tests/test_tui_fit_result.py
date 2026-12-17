"""What ``enter`` shows for a posting that got no CV: the fit result, or the error."""

from __future__ import annotations

import dataclasses
from io import StringIO
from pathlib import Path

from rich.console import Console
from textual.screen import Screen
from textual.widgets import Static

from dashboard_fixtures import BAD, STRONG, Harness
from lazyapply_core.domain import Job, JobState, MatchStatus
from lazyapply_core.jobs.states import advance, annotate
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.failed import FailedScreen
from lazyapply_core.tui.fit_look import matches_view
from lazyapply_core.tui.fit_result import FitResultScreen
from tui_fixtures import drive

BORDERLINE_TOP_K = 3
"""With the fakes, strong-match is BORDERLINE at 3 and GENERATE at 5 (README)."""


def _plain(renderable: object) -> str:
    console = Console(width=400, record=True, file=StringIO())
    console.print(renderable, markup=False)

    return console.export_text()


def _shown(screen: Screen[None]) -> str:
    return "\n".join(_plain(widget.content) for widget in screen.query(Static))


def _open(harness: Harness, job: Job) -> tuple[Screen[None], str]:
    """Let the queue settle, press enter on ``job``, and read the screen."""
    seen: list[tuple[Screen[None], str]] = []

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            harness.dashboard().select(job.job_id)
            await pilot.press("enter")
            await pilot.pause()
            seen.append((harness.app.screen, _shown(harness.app.screen)))

    drive(scenario)

    return seen[0]


def _borderline(cache: Path) -> tuple[Harness, Job]:
    harness = Harness(cache)
    harness.session = dataclasses.replace(harness.session, top_k=BORDERLINE_TOP_K)
    harness.app = LazyApplyApp(harness.session)

    return harness, harness.add(STRONG)


def test_a_skip_shows_its_gaps(seeded_cache: Path) -> None:
    """Catches gaps listed as bare ids (``ee_ce_degree``): the owner needs
    what the posting asked for and why nothing answered it."""
    harness = Harness(seeded_cache)
    job = harness.add(BAD)
    screen, text = _open(harness, job)

    assert isinstance(screen, FitResultScreen)
    assert "doesn't fit" in text
    unmet = [m for m in harness.job(job.job_id).matches if m.match.status is MatchStatus.NONE]
    assert unmet
    for item in unmet:
        assert item.requirement.text in text
        assert item.match.rationale in text


def test_borderline_is_not_called_doesnt_fit(seeded_cache: Path) -> None:
    """Catches one label for both verdicts: borderline gaps are arguable,
    and "doesn't fit" hides the posting most worth a second look."""
    harness, job = _borderline(seeded_cache)
    _, text = _open(harness, job)

    assert harness.job(job.job_id).verdict == "borderline"
    assert "borderline" in text
    assert "doesn't fit" not in text


def test_a_match_names_the_evidence_it_cites(seeded_cache: Path) -> None:
    """Catches a result that lists only what is missing: the spec wants each
    requirement's match with its citations, in words the owner wrote."""
    harness, job = _borderline(seeded_cache)
    _, text = _open(harness, job)

    cited = {eid for m in harness.job(job.job_id).matches for eid in m.match.evidence_ids}
    assert cited
    for evidence_id in cited:
        assert harness.session.evidence[evidence_id].title in text


def test_a_citation_to_removed_evidence_shows_its_id(seeded_cache: Path) -> None:
    """Catches a lookup that assumes the block is still on disk: the owner
    edits evidence, and opening last week's result would crash."""
    harness, job = _borderline(seeded_cache)
    _open(harness, job)
    ran = harness.job(job.job_id)

    cited = next(eid for m in ran.matches for eid in m.match.evidence_ids)
    assert cited in _plain(matches_view(ran, {}))


def test_a_job_from_before_matches_were_kept_still_lists_its_gaps() -> None:
    """Catches an empty screen for jobs already on disk, whose ``job.json``
    holds gap ids and no matches."""
    old = Job.model_validate(
        {
            "job_id": "2026-12-16-2053-0001",
            "profile_id": "dana-levi",
            "mode": "deep",
            "state": "doesnt_fit",
            "created_at": "2026-12-16T20:53:00",
            "verdict": "skip",
            "gaps": ["rtos_experience"],
        }
    )

    assert "rtos_experience" in _plain(matches_view(old, {}))


def test_a_failed_job_shows_the_error_and_retries(seeded_cache: Path) -> None:
    """Catches an error shown as a toast that is gone before it is read, or
    a retry that saves ``queued`` and never wakes the queue."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    running = annotate(advance(job, JobState.RUNNING), title="Backend Engineer")
    harness.session.jobs.save(
        advance(running, JobState.FAILED, error="claude: [not logged in]", finished_at="x")
    )

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(harness.app.screen, FailedScreen)
            text = _shown(harness.app.screen)
            assert "claude: [not logged in]" in text
            assert "Backend Engineer" in text
            await pilot.press("r")
            await harness.settle(pilot)
            assert harness.dashboard() is harness.app.screen

    drive(scenario)
    done = harness.job(job.job_id)
    assert (done.state, done.error) == (JobState.READY, None)
