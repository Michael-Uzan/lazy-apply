"""Reviewing a CV when something around it broke: its evidence, or ``out/``."""

from __future__ import annotations

from pathlib import Path

import pytest

from lazyapply_core.domain import JobState, Move
from lazyapply_core.jobs import run as jobs_run
from lazyapply_core.service.stored import current_cv
from lazyapply_core.tui.review.rows import RowKind
from review_fixtures import Harness, settle
from tui_fixtures import drive


def _notices(harness: Harness) -> str:
    return "\n".join(notice.message for notice in harness.app._notifications)


def test_a_failed_export_keeps_the_app_open(seeded_cache: Path) -> None:
    """Catches an export that expects only the service's refusals: a full disk
    or a read-only ``out/`` is an ``OSError``, and it closed the app."""
    harness = Harness(seeded_cache)
    harness.session.out_dir.write_text("a file where the folder should be")

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            await pilot.press("p")
            await settle(harness, pilot)
            assert "not exported" in _notices(harness)
            assert "○ not exported yet" in harness.bar()

    drive(scenario)
    job = harness.session.jobs.get(harness.job.job_id)
    assert job is not None
    assert job.state is JobState.READY


def test_a_full_disk_on_export_keeps_the_app_open(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches only the folder check being handled: a disk that fills during
    the write raises a plain ``OSError``, which closed the app."""
    harness = Harness(seeded_cache)

    def full_disk(*args: object, **kwargs: object) -> None:
        raise OSError("No space left on device")

    monkeypatch.setattr(jobs_run, "export_cv", full_disk)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            await pilot.press("p")
            await settle(harness, pilot)
            assert "not exported: No space left" in _notices(harness)

    drive(scenario)


def test_a_cv_whose_evidence_changed_is_shown_but_not_revised(seeded_cache: Path) -> None:
    """Catches the refusal to revise taken for a missing CV: renaming one
    cited block hid a finished CV behind "no CV to show", though its PDF is
    on disk and can still be read and exported."""
    harness = Harness(seeded_cache)
    assert harness.job.plan_key is not None
    stored = current_cv(harness.job.plan_key, deps=harness.session.deps, profile_id="dana-levi")
    del harness.session.evidence[stored.content.all_bullets[0].evidence_ids[0]]

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            assert any(row.kind is RowKind.BULLET for row in harness.screen.rows)
            assert "v1 original" in harness.bar()
            assert "evidence this CV cites has changed" in harness.bar()
            bullets = [r.kind for r in harness.screen.rows].index(RowKind.BULLET)
            harness.screen.select_row(bullets)
            await pilot.press("s")
            await settle(harness, pilot)
            assert "evidence this CV cites has changed" in _notices(harness)
            assert "v1 original" in harness.bar()
            await pilot.press("p")
            await settle(harness, pilot)
            assert "✓ exported" in harness.bar()

    drive(scenario)
    job = harness.session.jobs.get(harness.job.job_id)
    assert job is not None
    assert job.state is JobState.EXPORTED


def test_a_usable_cv_carries_no_warning(seeded_cache: Path) -> None:
    """Catches the stale line shown on every CV, or kept after a reload."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            assert "has changed" not in harness.bar()
            assert harness.first_bullet_offering(Move.SHORTER)
            await pilot.press("R")
            await pilot.pause()
            assert harness.app.screen is harness.screen

    drive(scenario)
