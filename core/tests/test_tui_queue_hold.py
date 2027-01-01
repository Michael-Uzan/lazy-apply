"""The queue while it runs: what stops a new start must also stop the next posting."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from dashboard_fixtures import STRONG, Harness, Held, Recorder
from lazyapply_core.domain import JobState
from lazyapply_core.jobs.run import ModelGone
from lazyapply_core.tui import queue as queue_module
from lazyapply_core.tui.reload import Reloaded
from lazyapply_core.tui.settings_screen import SettingsChanged
from reload_fixtures import copy_of_example, wait_for
from tui_fixtures import drive


def test_the_last_story_deleted_mid_run_leaves_the_next_posting_queued(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a hold checked only when the worker starts: a worker already running would take
    the next posting with no evidence and mark it failed. Also catches one that stops for good:
    the posting must start by itself when there is a story again."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    first, second = harness.add(STRONG), harness.add(STRONG)
    held = Held()
    monkeypatch.setattr(queue_module, "run_job", held)

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            await held.wait_started(pilot)
            harness.app.post_message(Reloaded(replace(harness.session, evidence={})))
            await wait_for(pilot, lambda: not harness.app.session.evidence, "no evidence")
            held.release.set()
            await harness.settle(pilot)
            assert harness.job(first.job_id).state is JobState.READY
            assert harness.job(second.job_id).state is JobState.QUEUED

            harness.app.post_message(Reloaded(harness.session))
            await wait_for(
                pilot,
                lambda: harness.job(second.job_id).state is JobState.READY,
                "the second posting to run",
                tries=1000,
            )

    drive(scenario)


# --- A model that is gone --------------------------------------------------------

GONE = "Claude does not offer claude-opus-5 to you: choose another model"


async def choose(harness: Harness, pilot: Any, **values: object) -> None:
    """Change settings as the Settings tab does."""
    settings = harness.app.session.settings.model_copy(update=values)
    harness.app.post_message(SettingsChanged(settings))
    await pilot.pause()


def states(harness: Harness, *jobs: Any) -> list[JobState]:
    return [harness.job(job.job_id).state for job in jobs]


def test_the_queue_pauses_and_the_posting_waits(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a queue that goes on to the next posting, which fails on the same model, or that
    pauses without saying which setting to change."""
    harness = Harness(seeded_cache)
    jobs = harness.add(STRONG), harness.add(STRONG)
    recorder = Recorder(fail_first=99, error=ModelGone(GONE))
    monkeypatch.setattr(queue_module, "run_job", recorder)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            assert GONE in harness.dashboard().banner_text()

    drive(scenario)
    assert states(harness, *jobs) == [JobState.QUEUED] * 2
    assert len(recorder.started) == 1


def test_choosing_another_model_starts_it_again(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a pause that only ``p`` ends: the owner did what the banner asked, and the queue
    would still stand there."""
    harness = Harness(seeded_cache)
    jobs = harness.add(STRONG), harness.add(STRONG)
    recorder = Recorder(fail_first=1, error=ModelGone(GONE))
    monkeypatch.setattr(queue_module, "run_job", recorder)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            await choose(harness, pilot, extraction_model="sonnet")
            await harness.settle(pilot)
            assert harness.dashboard().banner_text() == ""

    drive(scenario)
    assert states(harness, *jobs) == [JobState.READY] * 2


def test_a_model_chosen_while_the_posting_ran_does_not_pause(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review Focus 1. Catches a pause for a problem already solved, which no later change
    would end."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    held = Held(error=ModelGone(GONE))
    monkeypatch.setattr(queue_module, "run_job", held)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await held.wait_started(pilot)
            await choose(harness, pilot, extraction_model="sonnet")
            held.release.set()
            await harness.settle(pilot)
            assert harness.app.queue.paused_reason is None

    drive(scenario)
    assert states(harness, job) == [JobState.READY]


def test_another_setting_does_not_start_it(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches any change on Settings ending the pause: the posting would run into the same
    missing model."""
    harness = Harness(seeded_cache)
    harness.add(STRONG)
    recorder = Recorder(fail_first=99, error=ModelGone(GONE))
    monkeypatch.setattr(queue_module, "run_job", recorder)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            await choose(harness, pilot, max_years_back=5)
            await harness.settle(pilot)
            assert harness.app.queue.paused_reason == GONE

    drive(scenario)
    assert len(recorder.started) == 1


@pytest.mark.parametrize("why", ["by hand", "usage limit"])
def test_a_model_change_leaves_other_pauses_alone(
    why: str, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review Focus 3. Catches a queue the owner stopped starting by itself, and one that runs
    into the usage limit again for a change that has nothing to do with it."""
    harness = Harness(seeded_cache)
    harness.add(STRONG)
    recorder = Recorder(fail_first=1 if why == "usage limit" else 0)
    monkeypatch.setattr(queue_module, "run_job", recorder)
    if why == "by hand":
        harness.app.queue.pause()

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            before = list(recorder.started)
            reason = harness.app.queue.paused_reason
            await choose(harness, pilot, extraction_model="sonnet")
            await harness.settle(pilot)
            assert reason is not None
            assert harness.app.queue.paused_reason == reason
            assert recorder.started == before

    drive(scenario)


def test_a_pause_by_hand_outlasts_a_model_that_is_gone(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the missing model taking the place of a pause pressed while the posting ran: a
    change of model would then start a queue the owner had stopped."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    held = Held(error=ModelGone(GONE))
    monkeypatch.setattr(queue_module, "run_job", held)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await held.wait_started(pilot)
            harness.app.queue.pause()
            held.release.set()
            await harness.settle(pilot)
            await choose(harness, pilot, extraction_model="sonnet")
            await harness.settle(pilot)
            assert harness.app.queue.paused_reason == queue_module.PAUSED_BY_HAND

    drive(scenario)
    assert states(harness, job) == [JobState.QUEUED]
