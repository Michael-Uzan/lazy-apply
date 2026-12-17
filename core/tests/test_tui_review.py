"""The review screen, driven by Textual's pilot over a job the fakes made READY."""

from __future__ import annotations

import shutil
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from lazyapply_core.domain import Job, JobState, Mode, Move
from lazyapply_core.jobs.run import run_job
from lazyapply_core.jobs.states import advance
from lazyapply_core.service import revise_cv, undo_cv
from lazyapply_core.service.stored import current_cv
from lazyapply_core.tui import reviser as reviser_module
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.review.rows import RowKind
from lazyapply_core.tui.review.screen import ReviewScreen
from lazyapply_core.tui.session import Session
from service_fixtures import EXAMPLE
from tui_fixtures import RecordingOpener, drive, make_session

NOW = datetime(2026, 12, 16, 20, 53)


LINK = "https://www.linkedin.com/jobs/view/4012345678/"


def _ready(session: Session, url: str | None = None) -> Job:
    posting = (EXAMPLE / "roles" / "strong-match.txt").read_text()
    job = session.jobs.add(
        posting, profile_id=session.profile.profile_id, mode=Mode.DEEP, now=NOW, url=url
    )
    done = run_job(
        advance(job, JobState.RUNNING),
        posting,
        profile=session.profile,
        evidence=session.evidence,
        deps=session.deps,
        top_k=session.top_k,
        out_dir=session.settings.out_dir,
        now=NOW,
    )
    session.jobs.save(done)
    assert done.state is JobState.READY

    return done


class Harness:
    """A session with a READY job, and helpers to read the screen."""

    def __init__(self, cache: Path, url: str | None = None) -> None:
        self.opener = RecordingOpener()
        self.session = make_session(cache, opener=self.opener)
        self.job = _ready(self.session, url)
        self.app = LazyApplyApp(self.session)
        self.screen = self.review(self.job)

    def review(self, job: Job) -> ReviewScreen:
        return ReviewScreen(self.session, job, self.app.reviser)

    def bar(self) -> str:
        return self.screen.bar_text()

    def first_bullet_offering(self, move: Move) -> str:
        for row in self.screen.rows:
            item = self.screen.target_for(row)
            if row.kind is RowKind.BULLET and item is not None and move in item.moves:
                return row.spec
        raise AssertionError(f"no bullet offers {move}")


async def _settle(harness: Harness, pilot: Any) -> None:
    """Until no revision and no job is running, and the screens caught up."""
    for _ in range(1000):
        await pilot.pause(0.02)
        if not harness.app.queue.busy and not harness.app.reviser.running:
            await pilot.pause()
            return
    raise AssertionError("the app never went idle")


def test_a_move_makes_a_new_version_and_undo_redo_move_it(seeded_cache: Path) -> None:
    """Catches a move key that looks like it revised and changed nothing (the
    spike's fake moves), and undo/redo wired to the wrong service call."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            harness.screen.select(harness.first_bullet_offering(Move.SHORTER))
            await pilot.press("s")
            await _settle(harness, pilot)
            assert "v2 revised from v1" in harness.bar()
            await pilot.press("u")
            await _settle(harness, pilot)
            assert "v1 original" in harness.bar()
            await pilot.press("U")
            await _settle(harness, pilot)
            assert "v2 revised from v1" in harness.bar()

    drive(scenario)


def test_a_fact_row_offers_no_move(seeded_cache: Path) -> None:
    """Catches a move key that reaches the service from a profile row: the
    contact line has no target, so nothing may change."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            harness.screen.select_row(0)
            await pilot.press("s")
            await _settle(harness, pilot)
            assert "v1 original" in harness.bar()

    drive(scenario)


def test_export_writes_out_and_the_bar_says_so(seeded_cache: Path) -> None:
    """Catches an export that writes the file but leaves the job READY (the
    dashboard would still say "ready to review"), or a bar that does not
    say where the file went."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            await pilot.press("p")
            await _settle(harness, pilot)
            job = harness.session.jobs.get(harness.job.job_id)
            assert job is not None
            assert job.state is JobState.EXPORTED
            assert job.exported_path is not None
            assert Path(job.exported_path).is_file()
            assert "exported" in harness.bar()
            exported = Path(job.exported_path)
            assert f"out/{exported.parent.name}/{exported.name}" in harness.bar()

    drive(scenario)


def test_revising_after_export_marks_the_export_stale(seeded_cache: Path) -> None:
    """Review Focus 4. Catches a bar that keeps saying "exported" after a
    revision, when the file in ``out/`` holds the older version, and an
    ``o`` that opens that stale file instead of the live version."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            await pilot.press("p")
            await _settle(harness, pilot)
            harness.screen.select(harness.first_bullet_offering(Move.SHORTER))
            await pilot.press("s")
            await _settle(harness, pilot)
            assert "v2 not exported" in harness.bar()
            assert "holds v1" in harness.bar()
            await pilot.press("o")
            await _settle(harness, pilot)

    drive(scenario)
    assert harness.job.plan_key is not None
    live = harness.session.deps.cvs.pdf_path(harness.job.plan_key, 2)
    assert harness.opener.calls == [("open", str(live))]


def test_folder_before_export_says_there_is_none(seeded_cache: Path) -> None:
    """Catches ``f`` revealing a folder that does not exist yet (Finder shows
    an error) instead of saying so on screen."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            await pilot.press("f")
            await _settle(harness, pilot)

    drive(scenario)
    assert harness.opener.calls == []


def test_a_missing_cv_offers_retry(seeded_cache: Path) -> None:
    """Review Focus 5. Catches a traceback when the stored CV was deleted
    from ``.cache/``: the screen must show the service's refusal and let
    ``R`` put the posting back in the queue -- which, with the app's queue
    live, runs it again and stores a CV to review."""
    harness = Harness(seeded_cache)
    shutil.rmtree(harness.session.settings.cache_dir / "cvs")

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            assert harness.screen.refusal is not None
            await pilot.press("s")
            await pilot.press("R")
            await _settle(harness, pilot)
            await _settle(harness, pilot)

    drive(scenario)
    job = harness.session.jobs.get(harness.job.job_id)
    assert job is not None
    assert job.state is JobState.READY
    assert job.plan_key is not None
    assert current_cv(job.plan_key, deps=harness.session.deps).version == 1


def test_l_opens_the_postings_link_and_says_when_there_is_none(seeded_cache: Path) -> None:
    """Catches ``l`` opening a row's link (that is ``1``-``9``) instead of the
    posting's, or opening something when no link was given."""
    with_link, without = Harness(seeded_cache, url=LINK), Harness(seeded_cache)

    async def scenario(harness: Harness) -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            await pilot.press("l")
            await _settle(harness, pilot)

    drive(lambda: scenario(with_link))
    drive(lambda: scenario(without))
    assert with_link.opener.calls == [("url", LINK)]
    assert without.opener.calls == []


def test_redo_to_a_shorter_cv_keeps_a_row_selected(seeded_cache: Path) -> None:
    """Catches the old row number reselected after a reload: redoing a drop
    from the last row asked for a row that no longer exists and closed the app."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            harness.screen.select(harness.first_bullet_offering(Move.DROP))
            await pilot.press("x")
            await _settle(harness, pilot)
            await pilot.press("u")
            await _settle(harness, pilot)
            harness.screen.select_row(len(harness.screen.rows) - 1)
            await pilot.press("U")
            await _settle(harness, pilot)
            assert "v2 revised from v1" in harness.bar()

    drive(scenario)


def test_a_move_outlives_its_screen_and_blocks_a_second_one(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches "busy" kept on the screen: after ``esc`` and reopening, a second
    move started from v1 too and silently undid the first, and the reopened
    screen never showed the first one's result."""
    harness = Harness(seeded_cache)
    release = threading.Event()
    calls: list[str] = []

    def held(*args: Any, **kwargs: Any) -> Any:
        calls.append("revise")
        release.wait(10)
        return revise_cv(*args, **kwargs)

    monkeypatch.setattr(reviser_module, "revise_cv", held)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            harness.screen.select(harness.first_bullet_offering(Move.SHORTER))
            await pilot.press("s", "escape")
            harness.screen = harness.review(harness.job)
            await harness.app.push_screen(harness.screen)
            harness.screen.select(harness.first_bullet_offering(Move.DROP))
            await pilot.press("x")
            await pilot.pause()
            release.set()
            await _settle(harness, pilot)
            assert "v2 revised from v1" in harness.bar()

    drive(scenario)
    assert calls == ["revise"]


def test_the_bar_reads_what_out_really_holds(seeded_cache: Path) -> None:
    """Catches the exported version taken from this job's record alone: the
    same posting pasted twice shares one folder, so another job's export
    changed the file while this bar still said "exported"."""
    harness = Harness(seeded_cache)
    deps = harness.session.deps

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            harness.screen.select(harness.first_bullet_offering(Move.SHORTER))
            await pilot.press("s")
            await _settle(harness, pilot)
            await pilot.press("p")
            await pilot.pause()
            assert "✓ exported" in harness.bar()
            exported = harness.session.jobs.get(harness.job.job_id)
            assert exported is not None
            assert exported.exported_path is not None
            assert exported.plan_key is not None
            target = Path(exported.exported_path)

            first = undo_cv(exported.plan_key, deps=deps)
            target.write_bytes(first.pdf)
            await pilot.press("U")
            await pilot.pause()
            assert "v2 not exported" in harness.bar()
            assert "holds v1" in harness.bar()

            target.write_bytes(b"%PDF another CV")
            await pilot.press("u", "U")
            await pilot.pause()
            assert "holds another CV" in harness.bar()

            target.unlink()
            await pilot.press("u", "U")
            await pilot.pause()
            assert "not exported yet" in harness.bar()

    drive(scenario)
