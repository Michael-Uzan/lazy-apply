"""News that arrives while another tab is open, or before a tab was ever opened."""

from __future__ import annotations

import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from textual.widgets import Input, TextArea

from dashboard_fixtures import STRONG
from evidence_fixtures import pick
from lazyapply_core.domain import JobState, Move
from lazyapply_core.preferences import change
from lazyapply_core.service import revise_cv
from lazyapply_core.tui import folder_picker
from lazyapply_core.tui import reviser as reviser_module
from lazyapply_core.tui.profile import polish_screen
from lazyapply_core.tui.profile.polish_call import Polished
from lazyapply_core.tui.profile.polish_screen import PolishScreen
from lazyapply_core.tui.queue import QueueChanged
from lazyapply_core.tui.reload import Reloaded
from lazyapply_core.tui.reviser import Revised
from lazyapply_core.tui.settings_screen import SettingsChanged
from lazyapply_core.tui.tabs.names import Tab
from polish_fixtures import DASHBOARD, until
from reload_fixtures import wait_for
from review_fixtures import offering
from tabs_fixtures import Tabs, go
from test_tui_settings import _clean_environment, home
from tui_fixtures import drive

__all__ = ["_clean_environment", "home"]

SIZE = (160, 50)


def test_a_settings_change_reaches_every_tab(
    home: Path, tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a hand-over to the open tab's screens only: a CV reviewed later would keep the
    old limits."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.FACTS)
            settings = change("thresholds.min_score", 99, current=tabs.session.settings)
            tabs.app.post_message(SettingsChanged(settings))
            await pilot.pause()
            for tab in (Tab.FACTS, Tab.EVIDENCE, Tab.DASHBOARD, Tab.REVIEW):
                await go(pilot, tab)
                session = tabs.app.screen._session  # type: ignore[attr-defined]  # what it works with
                assert session is tabs.app.session, tab
                assert session.settings.thresholds.min_score == 99

    drive(scenario)


def test_a_reload_redraws_the_open_cv(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a CV that shows the old facts when its tab is opened again."""
    tabs = Tabs(tmp_path, seeded_cache)
    job = tabs.ready()

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            tabs.app.open_review(job)
            await pilot.pause()
            await go(pilot, Tab.FACTS)
            profile = tabs.session.profile.model_copy(update={"hobbies": "Chess"})
            tabs.app.post_message(Reloaded(replace(tabs.app.session, profile=profile)))
            await pilot.pause()
            await go(pilot, Tab.REVIEW)
            assert tabs.review.rows[-1].text == "Chess"

    drive(scenario)


def test_a_move_that_ends_elsewhere_is_there_on_return(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a finished move looked for on the open tab alone: Review would still show the
    version before, and the next move would be refused as working."""
    tabs = Tabs(tmp_path, seeded_cache)
    job = tabs.ready()
    release = threading.Event()

    def held(*args: Any, **kwargs: Any) -> Any:
        release.wait(10)
        return revise_cv(*args, **kwargs)

    monkeypatch.setattr(reviser_module, "revise_cv", held)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            tabs.app.open_review(job)
            await pilot.pause()
            tabs.review.select(offering(tabs.review, Move.SHORTER))
            await pilot.press("s")
            await go(pilot, Tab.FACTS)
            release.set()
            await wait_for(pilot, lambda: not tabs.app.reviser.running, "the move")
            await pilot.pause()
            await go(pilot, Tab.REVIEW)
            assert "v2 revised from v1" in tabs.review.bar_text()

    drive(scenario)


def test_a_draft_that_arrives_elsewhere_is_there_on_return(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a draft dropped because its screen was not showing: "polishing…" would stay up
    for good, over a call that was paid for."""
    tabs = Tabs(tmp_path, seeded_cache)
    release = threading.Event()
    real = polish_screen.call

    def held(*args: Any) -> Any:
        release.wait(10)
        return real(*args)

    monkeypatch.setattr(polish_screen, "call", held)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await pick(pilot, tabs.evidence, DASHBOARD)
            tabs.evidence.set_focus(None)
            await pilot.press("p")
            await until(pilot, lambda: isinstance(tabs.app.screen, PolishScreen))
            screen = tabs.app.screen
            assert isinstance(screen, PolishScreen) and screen.busy
            await go(pilot, Tab.FACTS)
            release.set()
            await until(pilot, lambda: not screen.busy)
            await go(pilot, Tab.EVIDENCE)
            assert tabs.app.screen is screen
            assert screen.query_one("#p-draft", TextArea).text

    drive(scenario)


def test_a_posting_that_finishes_elsewhere_shows_in_the_bar_and_the_list(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches the queue's news stopping at the open tab: the bar is how the owner learns,
    while writing a story, that a CV is waiting."""
    tabs = Tabs(tmp_path, seeded_cache)
    job = tabs.add(STRONG)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.FACTS)
            await tabs.settle(pilot)
            await pilot.pause()
            assert "1 ready" in tabs.bar()
            await go(pilot, Tab.DASHBOARD)
            assert "ready" in tabs.dashboard().status_of(job.job_id)

    drive(scenario)


def test_news_for_tabs_never_opened(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a handler that asks a screen with no children yet for one of them: the app
    would close on the first save of a run that never left one tab."""
    tabs = Tabs(tmp_path, seeded_cache)
    job = tabs.ready()

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            tabs.review.open_job(job)
            assert job.plan_key is not None
            settings = tabs.session.settings.model_copy(update={"max_revisions": 1})
            profile = tabs.session.profile.model_copy(update={"hobbies": "Chess"})
            request: Any = None
            for message in (
                SettingsChanged(settings),
                Reloaded(replace(tabs.session, profile=profile)),
                Revised(job.plan_key, "done", "information"),
                Polished(object(), request, None, ""),
                QueueChanged(),
            ):
                tabs.app.post_message(message)
            await pilot.pause()
            assert not any(tabs.app.tabs[tab].is_mounted for tab in Tab if tab != Tab.DASHBOARD)
            await go(pilot, Tab.REVIEW)
            assert tabs.review.rows[-1].text == "Chess"
            await go(pilot, Tab.EVIDENCE)
            assert tabs.evidence._session is tabs.app.session

    drive(scenario)


def test_removing_the_open_cvs_posting_empties_review(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a CV still offered for export after its posting was removed, and a removal
    that empties Review of somebody else's."""
    tabs = Tabs(tmp_path, seeded_cache)
    first, second = tabs.ready(), tabs.ready(positions=1)

    async def remove(pilot: Any, job_id: str) -> None:
        tabs.dashboard().select(job_id)
        await pilot.press("D", "y")
        await pilot.pause()

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            tabs.app.open_review(first)
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            await remove(pilot, second.job_id)
            assert tabs.review.job is not None and tabs.review.job.job_id == first.job_id
            await remove(pilot, first.job_id)
            assert tabs.review.job is None
            assert "no CV open" in tabs.bar()

    drive(scenario)


def test_retry_from_review_ends_on_the_dashboard(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches ``R`` leaving the reader on a CV that is back in the queue."""
    tabs = Tabs(tmp_path, seeded_cache)
    tabs.app.queue.paused_reason = "test"
    job = tabs.ready()
    assert job.plan_key is not None
    cvs = tabs.session.settings.cache_dir / "cvs"

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            for path in sorted(cvs.rglob("*"), reverse=True):
                path.unlink() if path.is_file() else path.rmdir()
            tabs.app.open_review(job)
            await pilot.pause()
            assert tabs.review.refusal is not None
            await pilot.press("R")
            await pilot.pause()
            assert tabs.app.current_mode == Tab.DASHBOARD
            assert tabs.review.job is None
            assert tabs.job(job.job_id).state is JobState.QUEUED
            assert "queued" in tabs.dashboard().status_of(job.job_id)

    drive(scenario)


def test_settings_reads_the_file_each_time_it_is_opened(
    home: Path, tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a screen that lives as long as the app and shows the values it started with,
    and a reread that closes the field somebody is typing in."""
    tabs = Tabs(tmp_path, seeded_cache)
    file = home / "settings.json"

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.SETTINGS)
            await go(pilot, Tab.DASHBOARD)
            file.write_text('{"max_years_back": 10}')
            await go(pilot, Tab.SETTINGS)
            assert "10" in tabs.settings.row_text("max_years_back").split()
            await pilot.pause()
            assert tabs.app.session.settings.max_years_back == 10
            tabs.settings.select("max_years_back")
            await pilot.press("enter", "ctrl+a", "ctrl+k", "7")
            await pilot.click("#tab-info")
            file.write_text('{"max_years_back": 12}')
            await pilot.pause()
            await go(pilot, Tab.SETTINGS)
            assert tabs.settings.query_one(".editing").query_one(Input).value == "7"

    drive(scenario)


@pytest.mark.parametrize("answer", ["CVs", None])
def test_finder_answers_while_another_tab_is_open(
    home: Path,
    tmp_path: Path,
    seeded_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
    answer: str | None,
) -> None:
    """Catches the answer lost with the switch, and the field it may open taking the keys
    from the tab in front."""
    closed = threading.Event()
    chosen = str(tmp_path / answer) if answer else None

    def choose(start: Path) -> str | None:
        closed.wait(5)
        return chosen

    monkeypatch.setattr(folder_picker, "available", lambda: True)
    monkeypatch.setattr(folder_picker, "choose_folder", choose)
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.SETTINGS)
            await pilot.press("enter")
            await go(pilot, Tab.DASHBOARD)
            focused = tabs.app.screen.focused
            closed.set()
            await wait_for(pilot, lambda: not tabs.settings.picking, "Finder's answer")
            await pilot.pause()
            assert tabs.app.current_mode == Tab.DASHBOARD
            assert tabs.app.focused is focused
            if chosen:
                assert str(tabs.app.session.settings.out_dir) == chosen
            await go(pilot, Tab.SETTINGS)
            assert len(tabs.settings.query(".editing")) == (0 if chosen else 1)

    drive(scenario)
