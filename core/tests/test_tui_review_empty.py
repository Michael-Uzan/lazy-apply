"""Review with no CV, and changing the CV it shows: it is one screen for the whole run."""

from __future__ import annotations

import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from textual.widgets import OptionList

from lazyapply_core.domain import Move
from lazyapply_core.service import revise_cv
from lazyapply_core.tui import reviser as reviser_module
from lazyapply_core.tui.review.screen import NO_CV, ReviewScreen
from profile_fixtures import shown
from review_fixtures import Harness, ready_job, settle
from tui_fixtures import drive

EVERY_KEY = (*"sedrxPOuUpoflRjk", "enter", "down")


def showing(screen: ReviewScreen, dom_id: str) -> bool:
    return all(node.display for node in screen.query_one(dom_id).ancestors_with_self)


def cursor(screen: ReviewScreen) -> int:
    selected = screen._selected()
    assert selected is not None

    return selected[0]


def test_with_no_cv_every_key_is_harmless(seeded_cache: Path) -> None:
    """Catches a key that assumes a CV: the tab can be opened before there is one, and
    ``f`` or ``l`` on it would close the app."""
    harness = Harness(seeded_cache)
    screen = ReviewScreen(harness.session, harness.app.reviser)

    async def scenario() -> None:
        async with harness.app.run_test(notifications=True) as pilot:
            await harness.app.push_screen(screen)
            assert screen.job is None
            assert showing(screen, "#no-cv") and not showing(screen, "#cv")
            assert NO_CV in shown(screen)
            for key in EVERY_KEY:
                await pilot.press(key)
            await pilot.pause()
            assert harness.app.screen is screen
            assert not harness.app._notifications

    drive(scenario)
    assert harness.opener.calls == []


def test_opening_another_cv_shows_it_from_the_top(seeded_cache: Path) -> None:
    """Catches the second CV drawn with the first one's rows or cursor, and the reverse:
    the same CV opened again losing the place the owner had reached."""
    harness = Harness(seeded_cache)
    second = ready_job(harness.session, positions=1)
    assert second.plan_key != harness.job.plan_key
    screen = harness.screen

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(screen)
            first_rows = screen.rows
            await pilot.press("down", "down", "down")
            assert cursor(screen) == 3
            screen.open_job(second)
            await pilot.pause()
            assert screen.job == second
            assert screen.rows != first_rows
            assert cursor(screen) == 0
            await pilot.press("down", "down")
            screen.open_job(second)
            await pilot.pause()
            assert cursor(screen) == 2

    drive(scenario)


def test_the_first_cv_opened_on_an_empty_review_takes_the_keys(seeded_cache: Path) -> None:
    """Catches a list that was hidden when the screen looked for something to focus: the
    CV would show, and the arrows would do nothing."""
    harness = Harness(seeded_cache)
    screen = ReviewScreen(harness.session, harness.app.reviser)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(screen)
            screen.open_job(harness.job)
            await pilot.pause()
            assert showing(screen, "#cv") and not showing(screen, "#no-cv")
            await pilot.press("down")
            assert cursor(screen) == 1

    drive(scenario)


def test_clear_empties_the_screen(seeded_cache: Path) -> None:
    """Catches a CV still shown, exported or revised after its posting was removed."""
    harness = Harness(seeded_cache)
    screen = harness.screen

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(screen)
            screen.clear()
            await pilot.pause()
            assert screen.job is None and screen.rows == ()
            assert showing(screen, "#no-cv") and not showing(screen, "#bar")
            await pilot.press("p", "s", "o")
            await pilot.pause()

    drive(scenario)
    assert harness.opener.calls == []
    assert harness.session.jobs.get(harness.job.job_id) == harness.job


def test_a_missing_cv_does_not_hide_the_next_one(seeded_cache: Path) -> None:
    """Catches a refusal left over from the CV before: the next CV would show under "no CV
    to show", and could not be revised."""
    harness = Harness(seeded_cache)
    gone = harness.job.model_copy(update={"job_id": "gone", "plan_key": "0" * 16})
    screen = harness.review(gone)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(screen)
            assert screen.refusal is not None
            screen.open_job(harness.job)
            await pilot.pause()
            assert screen.refusal is None
            assert "v1 original" in screen.bar_text()
            screen.open_job(gone)
            screen.clear()
            await pilot.pause()
            assert screen.refusal is None  # so R has nothing to send back

    drive(scenario)


def test_a_move_on_the_first_cv_ends_while_the_second_is_open(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a finished move that redraws whatever is open, or one lost because its CV
    was not showing when it ended."""
    harness = Harness(seeded_cache)
    second = ready_job(harness.session, positions=1)
    screen = harness.screen
    release = threading.Event()

    def held(*args: Any, **kwargs: Any) -> Any:
        release.wait(10)
        return revise_cv(*args, **kwargs)

    monkeypatch.setattr(reviser_module, "revise_cv", held)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(screen)
            screen.select(harness.first_bullet_offering(Move.SHORTER))
            await pilot.press("s")
            screen.open_job(second)
            await pilot.pause()
            await pilot.press("down", "down")
            rows = screen.rows
            release.set()
            await settle(harness, pilot)
            assert screen.rows is rows
            assert cursor(screen) == 2
            screen.open_job(harness.job)
            await pilot.pause()
            assert "v2 revised from v1" in screen.bar_text()

    drive(scenario)


def test_a_new_session_rereads_the_open_cv_and_keeps_the_cursor(seeded_cache: Path) -> None:
    """Catches a screen that keeps the profile it opened with: it lives as long as the app
    now, so a name corrected on Facts would never show."""
    harness = Harness(seeded_cache)
    screen = harness.screen
    renamed = harness.session.profile.model_copy(update={"hobbies": "Chess"})

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            screen.use(harness.session)  # before it is mounted: nothing to redraw yet
            await harness.app.push_screen(screen)
            await pilot.press("down", "down", "down")
            screen.use(replace(harness.session, profile=renamed))
            await pilot.pause()
            assert screen.rows[-1].text == "Chess"
            assert cursor(screen) == 3
            screen.clear()
            screen.use(harness.session)
            assert screen.query_one("#cv", OptionList).option_count == 0

    drive(scenario)
