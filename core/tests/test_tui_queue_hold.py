"""The queue while it runs: what stops a new start must also stop the next posting."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from dashboard_fixtures import STRONG, Harness, Held
from lazyapply_core.domain import JobState
from lazyapply_core.tui import queue as queue_module
from lazyapply_core.tui.reload import Reloaded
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
