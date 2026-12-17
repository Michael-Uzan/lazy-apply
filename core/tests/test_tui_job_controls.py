"""``t`` switches a posting between deep and quick, ``e`` edits or shows it,
``D`` removes it.

All write ``job.json`` while the queue's worker may be writing it too, so
these tests are about which write wins as much as about the keys.
"""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from textual.widgets import Input, TextArea

from dashboard_fixtures import BAD, LINK, STRONG, Harness, Held
from lazyapply_core.domain import JobState, Mode
from lazyapply_core.jobs.states import advance
from lazyapply_core.tui import queue as queue_module
from lazyapply_core.tui.posting_view import PostingView
from tui_fixtures import drive


def test_t_switches_a_waiting_posting_and_it_runs_that_way(seeded_cache: Path) -> None:
    """Catches ``t`` changing the row and not ``job.json``: the queue reads
    the mode from disk, so the posting would still stop for review."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    harness.app.queue.paused_reason = "test"

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            harness.dashboard().select(job.job_id)
            await pilot.press("t")
            await pilot.pause()
            assert harness.job(job.job_id).mode is Mode.QUICK
            assert "quick" in harness.dashboard().mode_of(job.job_id)
            await pilot.press("p")
            await harness.settle(pilot)

    drive(scenario)
    assert harness.job(job.job_id).state is JobState.EXPORTED


def test_switching_to_quick_mid_run_still_exports(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the mode read once, when the job starts: the CV is only
    exported at the end, so a switch while it is being written must count,
    and the worker's own saves must not write the old mode back."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    held = Held()
    monkeypatch.setattr(queue_module, "run_job", held)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await held.wait_started(pilot)
            harness.dashboard().select(job.job_id)
            await pilot.press("t")
            await pilot.pause()
            held.release.set()
            await harness.settle(pilot)

    drive(scenario)
    done = harness.job(job.job_id)
    assert (done.state, done.mode) == (JobState.EXPORTED, Mode.QUICK)


def test_e_edits_a_waiting_posting(seeded_cache: Path) -> None:
    """Catches an edit saved to the screen and not to ``posting.txt``, which
    is what the queue reads when the posting's turn comes."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    harness.app.queue.paused_reason = "test"

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            harness.dashboard().select(job.job_id)
            await pilot.press("e")
            await pilot.pause()
            area = pilot.app.screen.query_one(TextArea)
            assert area.text == STRONG
            area.text = BAD
            await pilot.press("ctrl+s")
            await pilot.pause()

    drive(scenario)
    assert harness.session.jobs.posting(job.job_id) == BAD
    assert harness.job(job.job_id).state is JobState.QUEUED


def test_e_on_a_posting_that_has_run_only_shows_it(seeded_cache: Path) -> None:
    """Catches a finished posting opened in an editor -- even a read-only one
    shows a cursor and takes focus. Its CV and verdict were made from exactly
    that text, so the view must offer nothing to type into or save."""
    harness = Harness(seeded_cache)
    job = harness.add(BAD, url=LINK)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            harness.dashboard().select(job.job_id)
            await pilot.press("e")
            await pilot.pause()
            view = pilot.app.screen
            assert isinstance(view, PostingView)
            assert not view.query(TextArea) and not view.query(Input)
            assert view.shown_text() == BAD
            await pilot.press("ctrl+s", "l")
            await pilot.pause()
            assert isinstance(pilot.app.screen, PostingView)
            await pilot.press("escape")
            await pilot.pause()
            assert pilot.app.screen is harness.dashboard()

    drive(scenario)
    assert harness.session.jobs.posting(job.job_id) == BAD
    assert harness.opener.calls == [("url", LINK)]


def test_an_edit_is_refused_when_the_posting_started_meanwhile(seeded_cache: Path) -> None:
    """Catches the save checking the state the box was opened with: the
    queue may have started the posting since, and the run would not match
    the text on disk."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    harness.app.queue.paused_reason = "test"

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            harness.dashboard().select(job.job_id)
            await pilot.press("e")
            await pilot.pause()
            harness.session.jobs.save(advance(harness.job(job.job_id), JobState.RUNNING))
            pilot.app.screen.query_one(TextArea).text = BAD
            await pilot.press("ctrl+s")
            await pilot.pause()

    drive(scenario)
    assert harness.session.jobs.posting(job.job_id) == STRONG


@pytest.mark.parametrize("broken", ["missing", "not utf-8"])
def test_an_unreadable_posting_does_not_close_the_app(seeded_cache: Path, broken: str) -> None:
    """Catches a posting read with no guard, or one that expects only a
    missing file: drawing the list, ``e`` and the queue's turn all read it,
    and each closed the app or stopped the queue."""
    harness = Harness(seeded_cache)
    bad, good = harness.add(STRONG), harness.add(STRONG)
    path = seeded_cache / "jobs" / bad.job_id / "posting.txt"
    path.unlink() if broken == "missing" else path.write_bytes(b"Z\xfcrich")
    harness.app.queue.paused_reason = "test"

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            harness.dashboard().select(bad.job_id)
            await pilot.press("e")
            await pilot.pause()
            assert pilot.app.screen is harness.dashboard()
            assert any("cannot be read" in n.message for n in harness.app._notifications)
            await pilot.press("p")
            await harness.settle(pilot)

    drive(scenario)
    assert harness.job(bad.job_id).state is JobState.FAILED
    assert "posting unreadable" in (harness.job(bad.job_id).error or "")
    assert harness.job(good.job_id).state is JobState.READY


def test_an_edited_posting_forgets_the_old_title(seeded_cache: Path) -> None:
    """Catches an edit that keeps what was read from the old text: a posting
    put back in the queue and replaced was still listed as the old role."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    harness.session.jobs.save(
        job.model_copy(
            update={"title": "Old", "company": "Old Co", "verdict": "skip", "gaps": ("a",)}
        )
    )
    harness.app.queue.paused_reason = "test"

    assert harness.app.queue.edit(job.job_id, BAD, LINK)

    edited = harness.job(job.job_id)
    assert (edited.title, edited.company, edited.verdict, edited.gaps) == (None, None, None, ())
    assert edited.url == LINK


def test_a_running_posting_is_not_removed_and_says_when_it_can_be(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches advice that does not work: pausing lets the running posting
    finish, so "pause the queue first" left it just as unremovable."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    held = Held()
    monkeypatch.setattr(queue_module, "run_job", held)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await held.wait_started(pilot)
            await pilot.press("D", "y")
            await pilot.pause()
            notices = [n.message for n in harness.app._notifications]
            assert any("once it has finished" in notice for notice in notices)
            held.release.set()
            await harness.settle(pilot)
            await pilot.press("D", "y")
            await pilot.pause()

    drive(scenario)
    assert harness.session.jobs.get(job.job_id) is None


def test_a_remove_waits_for_the_worker_taking_the_job(seeded_cache: Path) -> None:
    """Catches a remove outside the queue's lock: the worker could mark the
    job running between the check and the delete, then save it back as half a
    folder."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)
    queue = harness.app.queue
    removing = threading.Thread(target=lambda: queue.remove(job.job_id))

    with queue._lock:
        removing.start()
        removing.join(0.2)
        assert removing.is_alive()
        assert harness.session.jobs.get(job.job_id) is not None
    removing.join(5)

    assert harness.session.jobs.get(job.job_id) is None
