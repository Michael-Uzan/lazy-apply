"""Quitting with work in progress: the app closes now, and nothing is lost."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from dashboard_fixtures import STRONG, Harness
from lazyapply_core.domain import Job, JobState
from lazyapply_core.jobs import run as jobs_run
from lazyapply_core.tui import app as app_module
from lazyapply_core.tui import queue as queue_module
from lazyapply_core.tui.app import KILLED, LazyApplyApp
from tui_fixtures import drive

STUCK_FOR_S = 20.0
"""How long the stub job runs if nothing releases it; a quit must not wait for it."""


class Stuck:
    """Stands in for ``run_job``: blocks, then finishes the job for real."""

    def __init__(self) -> None:
        self.started: list[str] = []
        self.release = threading.Event()
        self.ended = threading.Event()

    def __call__(self, job: Job, posting: str, **kwargs: Any) -> Job:
        self.started.append(job.job_id)
        try:
            self.release.wait(STUCK_FOR_S)
            return jobs_run.run_job(job, posting, **kwargs)
        finally:
            self.ended.set()


def test_quit_does_not_wait_and_starts_nothing_more(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches ``q`` closing the screen while the worker drains the queue
    behind a terminal that looks hung, spending the subscription on postings
    meant for next time -- or a late save that marks the job failed."""
    harness = Harness(seeded_cache)
    first, second = harness.add(STRONG).job_id, harness.add(STRONG).job_id
    stuck = Stuck()
    monkeypatch.setattr(queue_module, "run_job", stuck)
    killed: list[bool] = []
    monkeypatch.setattr(app_module, "stop_running", lambda: killed.append(True))

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            while not stuck.started:
                await pilot.pause(0.02)
            await pilot.press("q")

    begun = time.monotonic()
    drive(scenario)
    assert time.monotonic() - begun < STUCK_FOR_S / 2
    assert killed

    stuck.release.set()
    assert stuck.ended.wait(10)
    time.sleep(0.2)  # room for a wrong late save, or a wrong second job
    assert stuck.started == [first]
    assert harness.job(first).state is JobState.RUNNING
    assert harness.job(second).state is JobState.QUEUED

    monkeypatch.setattr(queue_module, "run_job", jobs_run.run_job)
    harness.app = LazyApplyApp(harness.session)

    async def next_time() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)

    drive(next_time)
    assert harness.job(first).state is JobState.READY
    assert harness.job(second).state is JobState.READY


def test_the_process_ends_while_a_job_is_stuck(seeded_cache: Path) -> None:
    """Catches a worker thread Python waits for at exit: the screen is gone,
    so only a whole process can show the terminal never coming back."""
    probe = f"""
import sys, time
from pathlib import Path

sys.path.insert(0, {str(Path(__file__).parent)!r})
from dashboard_fixtures import STRONG, Harness
from lazyapply_core.tui import queue
from tui_fixtures import drive

started = []

def stuck(*args, **kwargs):
    started.append(True)
    time.sleep({STUCK_FOR_S})

queue.run_job = stuck
harness = Harness(Path({str(seeded_cache)!r}))
harness.add(STRONG)

async def scenario():
    async with harness.app.run_test() as pilot:
        while not started:
            await pilot.pause(0.02)
        await pilot.press("q")

drive(scenario)
"""
    begun = time.monotonic()
    subprocess.run([sys.executable, "-c", probe], check=True, timeout=60)

    assert time.monotonic() - begun < STUCK_FOR_S / 2


def test_a_kill_closes_the_app_like_a_quit(seeded_cache: Path) -> None:
    """Catches ``kill`` ending the process where it stands: the terminal keeps
    the app's key settings, so in the next program Ctrl+C and Enter only print
    ``^C`` and ``^M``. The handler set here is what an unhandled kill reaches,
    in place of the test run itself."""
    harness = Harness(seeded_cache)
    unhandled: list[int] = []
    before = signal.signal(signal.SIGTERM, lambda number, _: unhandled.append(number))

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            os.kill(os.getpid(), signal.SIGTERM)
            await pilot.pause(0.2)

    try:
        drive(scenario)
    finally:
        signal.signal(signal.SIGTERM, before)

    assert not unhandled
    assert harness.app.return_code == KILLED
