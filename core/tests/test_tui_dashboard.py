"""The dashboard and its queue, driven by Textual's pilot over the fakes.

The queue's worker is a real thread running the real ``run_job``; only the
tests about order and the usage limit swap ``run_job`` for a recording
stand-in, because they are about the loop around it, not the pipeline.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from textual.widgets import Static, TextArea

from dashboard_fixtures import BAD, STRONG, Harness, Recorder, paste
from lazyapply_core.domain import Job, JobState, Mode
from lazyapply_core.jobs import run as jobs_run
from lazyapply_core.jobs.states import advance, annotate
from lazyapply_core.tui import queue as queue_module
from lazyapply_core.tui.fit_result import FitResultScreen
from lazyapply_core.tui.paste import PasteScreen
from lazyapply_core.tui.review.screen import ReviewScreen
from tui_fixtures import drive


def test_a_pasted_posting_runs_and_becomes_ready(seeded_cache: Path) -> None:
    """Catches a paste that writes the job folder and never wakes the queue,
    so the posting sits ``queued`` until the next start."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await paste(pilot, STRONG)
            await harness.settle(pilot)
            (job,) = harness.session.jobs.jobs(harness.session.profile.profile_id)
            assert job.state is JobState.READY
            assert "ready to review" in harness.dashboard().status_of(job.job_id)

    drive(scenario)


def test_the_header_names_the_profile(seeded_cache: Path) -> None:
    """Catches a header with the person's name alone: one person has several
    profiles, so every one of them would open the same-looking screen and a
    posting could be pasted into the wrong one."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test():
            who = harness.dashboard().query_one("#who", Static)
            assert str(who.render()) == "lazy apply · Dana Levi · dana-levi"

    drive(scenario)


def test_postings_run_one_at_a_time_in_paste_order(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a worker started per paste (two pipelines racing for one
    subscription), or a queue that takes the newest job first."""
    harness = Harness(seeded_cache)
    ids = [harness.add(STRONG).job_id, harness.add(BAD).job_id, harness.add(STRONG).job_id]
    recorder = Recorder()
    monkeypatch.setattr(queue_module, "run_job", recorder)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)

    drive(scenario)
    assert recorder.started == ids
    assert recorder.overlap == 1


def test_usage_limit_pauses_and_fails_nothing(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review Focus 2. Catches the limit recorded as a failure (every waiting
    job would then fail the same way, one after another), or the running job
    left ``running`` with nothing running it."""
    harness = Harness(seeded_cache)
    ids = [harness.add(STRONG).job_id for _ in range(3)]
    recorder = Recorder(fail_first=99)
    monkeypatch.setattr(queue_module, "run_job", recorder)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            assert harness.app.queue.paused_reason is not None
            assert "usage limit" in harness.dashboard().banner_text()

    drive(scenario)
    assert len(recorder.started) == 1
    assert [harness.job(job_id).state for job_id in ids] == [JobState.QUEUED] * 3


def test_resume_continues_the_queue(seeded_cache: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a resume that clears the banner but never starts the worker
    again, so the queue looks live and does nothing."""
    harness = Harness(seeded_cache)
    ids = [harness.add(STRONG).job_id, harness.add(BAD).job_id]
    monkeypatch.setattr(queue_module, "run_job", Recorder(fail_first=1))

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            assert harness.app.queue.paused_reason is not None
            await pilot.press("p")
            await harness.settle(pilot)
            assert harness.app.queue.paused_reason is None
            assert harness.dashboard().banner_text() == ""

    drive(scenario)
    states = [harness.job(job_id).state for job_id in ids]
    assert states == [JobState.READY, JobState.DOESNT_FIT]


def test_a_job_left_running_is_rerun_on_start(seeded_cache: Path) -> None:
    """Review Focus 1. Catches a start-up that lists a job ``running`` from a
    process that died, which no worker will ever finish."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    harness.session.jobs.save(advance(job, JobState.RUNNING))

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)

    drive(scenario)
    assert harness.job(job.job_id).state is JobState.READY


def test_enter_opens_review_or_fit_result_by_state(seeded_cache: Path) -> None:
    """Catches ``enter`` opening the review screen for a posting that does
    not fit (it has no CV, so the screen could only show a refusal)."""
    harness = Harness(seeded_cache)
    fits, skips = harness.add(STRONG).job_id, harness.add(BAD).job_id

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            harness.dashboard().select(fits)
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(harness.app.screen, ReviewScreen)
            await pilot.press("escape")
            await pilot.pause()
            harness.dashboard().select(skips)
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(harness.app.screen, FitResultScreen)

    drive(scenario)


def test_an_empty_paste_adds_no_job(seeded_cache: Path) -> None:
    """Catches a blank paste queued as a job, which would fail extraction a
    minute later with a far less useful message."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await paste(pilot, "  \n\t\n")
            assert isinstance(harness.app.screen, PasteScreen)

    drive(scenario)
    assert harness.session.jobs.jobs(harness.session.profile.profile_id) == ()


def test_remove_asks_first(seeded_cache: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches ``D`` deleting on the keypress: the folder holds a posting
    the owner pasted, and nothing else keeps a copy."""
    harness = Harness(seeded_cache)
    job = harness.add(BAD)
    monkeypatch.setattr(queue_module, "run_job", Recorder())

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            harness.dashboard().select(job.job_id)
            await pilot.press("D", "n")
            await pilot.pause()
            assert harness.session.jobs.get(job.job_id) is not None
            await pilot.press("D", "y")
            await pilot.pause()
            assert harness.session.jobs.get(job.job_id) is None

    drive(scenario)


def test_a_running_job_is_named_as_soon_as_it_is_read(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches title and company saved only when the job finishes: the
    dashboard would say "reading the posting" through a minute of writing."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    named, release = threading.Event(), threading.Event()

    def held(running: Job, posting: str, **kwargs: Any) -> Job:
        kwargs["named"](annotate(running, title="Backend Engineer", company="Acme"))
        named.set()
        release.wait(5)
        real: Callable[..., Job] = jobs_run.run_job
        return real(running, posting, **kwargs)

    monkeypatch.setattr(queue_module, "run_job", held)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            for _ in range(100):
                await pilot.pause()
                if named.is_set():
                    break
            saved = harness.job(job.job_id)
            assert (saved.state, saved.title) == (JobState.RUNNING, "Backend Engineer")
            release.set()
            await harness.settle(pilot)

    drive(scenario)


def test_ctrl_t_and_a_click_on_the_mode_both_switch_it(seeded_cache: Path) -> None:
    """Catches a mode switch that changes the label and not the job: a
    posting meant for quick would wait for a review nobody planned."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await pilot.press("n")
            await pilot.pause()
            await pilot.press("ctrl+t", "ctrl+t")  # quick, then deep again
            await pilot.click("#paste-mode")  # quick
            await pilot.pause()
            pilot.app.screen.query_one(TextArea).text = BAD
            await pilot.press("ctrl+s")
            await harness.settle(pilot)

    drive(scenario)
    (job,) = harness.session.jobs.jobs(harness.session.profile.profile_id)
    assert job.mode is Mode.QUICK
