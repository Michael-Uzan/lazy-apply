"""What ``enter`` shows for a posting that got no CV: the fit result, or the error."""

from __future__ import annotations

import dataclasses
from io import StringIO
from pathlib import Path
from typing import Any

from rich.console import Console
from textual.screen import Screen
from textual.widgets import Static

from dashboard_fixtures import BAD, STRONG, Harness
from lazyapply_core.domain import EvidencePack, Job, JobState, MatchStatus, Profile
from lazyapply_core.evaluate.cache import CachingEvaluator
from lazyapply_core.evaluate.fake import OverlapEvaluator
from lazyapply_core.evaluate.schema import Judgment
from lazyapply_core.jobs.states import advance, annotate
from lazyapply_core.settings_file import OFFERED
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.failed import FailedScreen
from lazyapply_core.tui.fit_look import matches_view
from lazyapply_core.tui.fit_result import FitResultScreen
from lazyapply_core.tui.settings_screen import SettingsScreen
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


class CountingEvaluator:
    """The fake judge, counting the questions that reach it."""

    def __init__(self) -> None:
        self.calls = 0
        self._inner = OverlapEvaluator()

    def judge(self, pack: EvidencePack, profile: Profile) -> Judgment:
        self.calls += 1

        return self._inner.judge(pack, profile)


def _counted_borderline(cache: Path) -> tuple[Harness, Job, CountingEvaluator]:
    """A borderline posting judged through the real judgment cache. The fake
    is never cached on its own, and the cache is what makes a retry free."""
    counting = CountingEvaluator()
    harness = Harness(cache)
    evaluator = CachingEvaluator(counting, directory=cache / "judgments", model_id="counted")
    deps = dataclasses.replace(harness.session.deps, evaluator=evaluator)
    harness.session = dataclasses.replace(harness.session, top_k=BORDERLINE_TOP_K, deps=deps)
    harness.app = LazyApplyApp(harness.session)

    return harness, harness.add(STRONG), counting


async def _lower_thresholds(pilot: Any) -> None:
    """Through the settings screen: write a CV from 60% coverage and any score."""
    await pilot.press("1")
    await pilot.pause()
    assert isinstance(pilot.app.screen, SettingsScreen)
    steps = OFFERED.index("thresholds.generate_at")
    await pilot.press(*["down"] * steps, "enter", "ctrl+a", "ctrl+k", "6", "0", "enter")
    await pilot.press("down", "enter", "ctrl+a", "ctrl+k", "0", "enter", "4")
    await pilot.pause()


def test_a_lower_threshold_lets_a_refused_posting_through(seeded_cache: Path) -> None:
    """Catches ``doesnt_fit`` kept final, so lowering a threshold could not
    help the posting that prompted it; and a retry that asks Claude again
    for a judgment it already has."""
    harness, job, counting = _counted_borderline(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            assert harness.job(job.job_id).verdict == "borderline"
            await _lower_thresholds(pilot)
            harness.dashboard().select(job.job_id)
            await pilot.press("r")
            await harness.settle(pilot)

    drive(scenario)
    assert harness.job(job.job_id).state is JobState.READY
    assert counting.calls == 1


def test_r_on_the_fit_result_retries_and_goes_back(seeded_cache: Path) -> None:
    """Catches a key listed on the screen that does nothing there."""
    harness, job = _borderline(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            harness.dashboard().select(job.job_id)
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(harness.app.screen, FitResultScreen)
            assert "r try again" in _shown(harness.app.screen)
            harness.app.queue.paused_reason = "test"  # hold it in the queue to look at
            await pilot.press("r")
            await pilot.pause()
            assert harness.dashboard() is harness.app.screen

    drive(scenario)
    assert harness.job(job.job_id).state is JobState.QUEUED


def test_a_retried_posting_drops_its_old_verdict(seeded_cache: Path) -> None:
    """Catches a queued row still saying "borderline", with gaps on the fit
    screen from a verdict that no longer holds."""
    harness, job = _borderline(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            harness.app.queue.paused_reason = "test"
            assert harness.app.queue.retry(job.job_id)

    drive(scenario)
    queued = harness.job(job.job_id)
    assert (queued.state, queued.verdict, queued.gaps, queued.matches) == (
        JobState.QUEUED,
        None,
        (),
        (),
    )
    assert queued.title is not None


def test_r_on_a_ready_posting_says_what_can_be_retried(seeded_cache: Path) -> None:
    """Catches a ready CV thrown back into the queue by a stray key."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            harness.dashboard().select(job.job_id)
            await pilot.press("r")
            await pilot.pause()
            notices = [notice.message for notice in harness.app._notifications]
            assert "only a posting that failed or did not fit can be retried" in notices

    drive(scenario)
    assert harness.job(job.job_id).state is JobState.READY
