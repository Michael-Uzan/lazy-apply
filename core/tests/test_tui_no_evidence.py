"""Starting with no evidence: the profile screen opens, nothing runs, paste refuses."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dashboard_fixtures import STRONG, Harness
from lazyapply_core.cli import app as cli_app
from lazyapply_core.domain import JobState
from lazyapply_core.jobs.states import advance
from lazyapply_core.tui.dashboard import DashboardScreen
from lazyapply_core.tui.failed import FailedScreen
from lazyapply_core.tui.fit_result import FitResultScreen
from lazyapply_core.tui.profile.screen import ProfileScreen
from service_fixtures import EXAMPLE
from tui_fixtures import drive

REFUSAL = "add your evidence first: press v (new files are read at the next start)"


def bare_harness(tmp_path: Path, cache: Path, *, keep_evidence: bool = False) -> Harness:
    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)
    if not keep_evidence:
        for each in (data / "evidence").glob("*.md"):
            each.unlink()

    return Harness(cache, data)


def test_f_and_v_open_the_profile_screen_on_their_tab(seeded_cache: Path) -> None:
    """Catches both keys opening the same tab, or only one being bound: the
    owner presses v to add stories and would land on the contact form."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            for key, tab in (("f", "facts"), ("v", "evidence")):
                await pilot.press(key)
                await pilot.pause()
                assert isinstance(harness.app.screen, ProfileScreen)
                assert harness.app.screen.query_one("#evidence").display is (tab == "evidence")
                await pilot.press("escape")
                await pilot.pause()
                assert isinstance(harness.app.screen, DashboardScreen)

    drive(scenario)


def test_with_no_evidence_the_app_opens_on_hard_facts(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a start that lands on an empty dashboard whose only key (n)
    refuses: a new user needs to be taken to where they begin. Also catches a
    profile screen that cannot be left, by checking esc reaches the dashboard."""
    harness = bare_harness(tmp_path, seeded_cache)
    assert harness.session.evidence == {}

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            await pilot.pause()
            assert isinstance(harness.app.screen, ProfileScreen)
            assert not harness.app.screen.query_one("#evidence").display
            await pilot.press("escape")
            await pilot.pause()
            assert isinstance(harness.app.screen, DashboardScreen)

    drive(scenario)


def test_with_evidence_the_app_opens_on_the_dashboard(seeded_cache: Path) -> None:
    """Catches the profile screen pushed on every start, not only a bare one."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await pilot.pause()
            assert isinstance(harness.app.screen, DashboardScreen)

    drive(scenario)


def test_with_no_evidence_a_queued_job_stays_queued(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a queue that runs a posting over zero evidence: it would judge
    every requirement a gap and report a confident, wrong 'does not fit'. A
    guard only in the paste handler would miss a job already on disk."""
    harness = bare_harness(tmp_path, seeded_cache)
    job = harness.add(STRONG)

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            await pilot.pause(0.5)
            assert harness.app.queue.busy is False
            assert harness.job(job.job_id).state is JobState.QUEUED
            assert harness.app.queue.retry(job.job_id) is False  # not failed; still no run
            harness.app.queue.resume()
            await pilot.pause(0.3)
            assert harness.job(job.job_id).state is JobState.QUEUED

    drive(scenario)


def test_paste_with_no_evidence_says_to_add_evidence_first(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a paste that opens the editor and queues a job that can never
    run, leaving the owner to wonder why nothing moves."""
    harness = bare_harness(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50), notifications=True) as pilot:
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            await pilot.press("n")
            await pilot.pause()
            assert isinstance(harness.app.screen, DashboardScreen)
            assert [note.message for note in harness.app._notifications] == [REFUSAL]

    drive(scenario)
    assert harness.session.jobs.jobs(harness.session.profile.profile_id) == ()


def test_the_footer_names_f_and_v() -> None:
    """Catches bindings with no hint: the keys would exist and nobody find them."""
    from lazyapply_core.tui.dashboard import KEY_HELP

    assert "f hard facts" in KEY_HELP
    assert "v evidence" in KEY_HELP


def test_the_tui_command_starts_on_an_empty_evidence_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches ``load_evidence_dir`` raising on an empty folder inside the
    command, so a brand-new user's first ``lazyapply tui`` ends in an error
    instead of the screen that would let them add evidence."""
    from lazyapply_core.tui.app import LazyApplyApp

    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)
    for each in (data / "evidence").glob("*.md"):
        each.unlink()
    seen: list[object] = []
    monkeypatch.setattr(LazyApplyApp, "run", lambda self, **_: seen.append(self.session))
    monkeypatch.setattr("lazyapply_core.compose.render.weasy.assert_fonts_available", lambda: None)
    result = CliRunner().invoke(
        cli_app, ["tui", "--fake", "--data-dir", str(data), "--cache-dir", str(tmp_path / "c")]
    )

    assert result.exit_code == 0, result.output
    (session,) = seen
    assert session.evidence == {}  # type: ignore[attr-defined]


def test_review_retry_with_no_evidence_changes_nothing(seeded_cache: Path) -> None:
    """Catches ``R`` re-queueing a finished CV when nothing can run: it would
    clear the plan key and the export link, and the CV would be lost to a job
    that never starts."""
    from review_fixtures import Harness as ReviewHarness

    harness = ReviewHarness(seeded_cache)
    shutil.rmtree(harness.session.settings.cache_dir / "cvs")
    before = harness.session.jobs.get(harness.job.job_id)
    harness.session.evidence.clear()

    async def scenario() -> None:
        async with harness.app.run_test(notifications=True) as pilot:
            await harness.app.push_screen(harness.screen)
            assert harness.screen.refusal is not None
            await pilot.press("R")
            await pilot.pause()
            assert harness.app.screen is harness.screen
            assert REFUSAL in [note.message for note in harness.app._notifications]

    drive(scenario)
    assert harness.session.jobs.get(harness.job.job_id) == before


def test_dashboard_retry_with_no_evidence_leaves_a_failed_job_failed(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches ``r`` queueing a failed posting that the guard on the queue then
    never runs: the row would say 'queued' for ever."""
    harness = bare_harness(tmp_path, seeded_cache)
    job = harness.add(STRONG)
    failed = advance(job, JobState.RUNNING)
    failed = advance(failed, JobState.FAILED, error="boom")
    harness.session.jobs.save(failed)

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50), notifications=True) as pilot:
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            await pilot.press("r")
            await pilot.pause()
            assert REFUSAL in [note.message for note in harness.app._notifications]

    drive(scenario)
    assert harness.job(job.job_id).state is JobState.FAILED


def _screen_retry_leaves_job(tmp_path: Path, cache: Path, kind: str) -> None:
    harness = bare_harness(tmp_path, cache)
    job = harness.add(STRONG)
    running = advance(job, JobState.RUNNING)
    if kind == "failed":
        stored = advance(running, JobState.FAILED, error="boom")
    else:
        stored = advance(running, JobState.DOESNT_FIT, verdict="weak", gaps=("kubernetes",))
    harness.session.jobs.save(stored)
    screen = (
        FailedScreen(harness.session, stored, harness.app.queue)
        if kind == "failed"
        else FitResultScreen(harness.session, stored, harness.app.queue)
    )

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50), notifications=True) as pilot:
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            await harness.app.push_screen(screen)
            await pilot.press("r")
            await pilot.pause()
            assert harness.app.screen is screen
            assert REFUSAL in [note.message for note in harness.app._notifications]

    drive(scenario)
    assert harness.job(job.job_id) == stored


def test_failed_screen_retry_with_no_evidence_changes_nothing(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a retry that requeues before the evidence guard runs: the job
    would sit 'queued' for ever, its error gone and nothing to run it."""
    _screen_retry_leaves_job(tmp_path, seeded_cache, "failed")


def test_fit_result_retry_with_no_evidence_keeps_verdict_and_gaps(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a retry that clears the verdict and gaps of a posting that did
    not fit, then never runs it: the owner loses the explanation for nothing."""
    _screen_retry_leaves_job(tmp_path, seeded_cache, "fit")
