"""Where the app opens, what the dashboard says until it is ready, and a new user's whole way
from an empty profile to the first posting."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from textual.widgets import Input, OptionList, Static, TextArea

from dashboard_fixtures import BAD, LINK, NOW, STRONG
from evidence_fixtures import choose
from lazyapply_core.domain import Mode
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.dashboard import DashboardScreen
from lazyapply_core.tui.paste import PasteScreen
from lazyapply_core.tui.posting_view import PostingView
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.tabs.needs import Needs
from lazyapply_core.tui.tabs.unready import READY
from profile_fixtures import SAVED, field
from reload_fixtures import copy_of_example, wait_for
from start_fixtures import said
from tabs_fixtures import Tabs, go
from tui_fixtures import RecordingOpener, drive, make_session

SIZE = (160, 50)
NO_KEY = Needs(voyage_key=False)


def bare(session: Session, *, facts: bool = True, stories: bool = True) -> Session:
    """``session`` without its facts or its stories."""
    empty = session.profile.model_copy(update={"positions": (), "education": ()})
    if not facts:
        session = replace(session, profile=empty)

    return session if stories else replace(session, evidence={})


@pytest.mark.parametrize(
    ("facts", "stories", "needs", "tab"),
    [
        (False, False, NO_KEY, Tab.INFO),
        (False, False, Needs(), Tab.INFO),
        (True, False, Needs(), Tab.EVIDENCE),
        (False, True, Needs(), Tab.FACTS),
        (True, True, NO_KEY, Tab.SETTINGS),
        (True, True, Needs(), Tab.DASHBOARD),
    ],
)
def test_where_the_app_opens(
    seeded_cache: Path, facts: bool, stories: bool, needs: Needs, tab: Tab
) -> None:
    """Catches a start that asks only for evidence: a new user would land on a form with no
    word of what it is for, and one with no key on a dashboard that refuses them."""
    whole = make_session(seeded_cache, opener=RecordingOpener())
    app = LazyApplyApp(replace(bare(whole, facts=facts, stories=stories), needs=needs))

    async def scenario() -> None:
        async with app.run_test(size=SIZE, notifications=True) as pilot:
            await pilot.pause()
            assert app.current_mode == tab
            assert READY not in said(app)

    drive(scenario)


def block(app: LazyApplyApp) -> str:
    """The message over the list, empty while it is not shown."""
    widget = app.screen.query_one("#unready", Static)

    return str(widget.render()) if widget.display else ""


def rows(app: LazyApplyApp) -> list[str]:
    listing = app.screen.query_one("#jobs", OptionList)

    return [str(listing.get_option_at_index(i).prompt) for i in range(listing.option_count)]


def test_an_unready_dashboard_says_what_to_finish(seeded_cache: Path) -> None:
    """Catches a dashboard that offers ``n`` and then refuses it."""
    app = LazyApplyApp(bare(make_session(seeded_cache, opener=RecordingOpener()), stories=False))

    async def scenario() -> None:
        async with app.run_test(size=SIZE, notifications=True) as pilot:
            await go(pilot, Tab.DASHBOARD)
            assert "✗ Evidence   write one story          press 3" in block(app)
            assert "press 1" not in block(app) and "press 2" not in block(app)
            assert rows(app) == ["no postings yet"]
            await pilot.press("n")
            await pilot.pause()
            assert isinstance(app.screen, DashboardScreen)
            assert said(app) == ["finish first: write one story (press 3)"]

    drive(scenario)


def test_missing_facts_also_refuse_a_posting(seeded_cache: Path) -> None:
    """Catches ``n`` asking what holds the queue, which facts never do."""
    app = LazyApplyApp(bare(make_session(seeded_cache, opener=RecordingOpener()), facts=False))

    async def scenario() -> None:
        async with app.run_test(size=SIZE, notifications=True) as pilot:
            await go(pilot, Tab.DASHBOARD)
            await pilot.press("n")
            await pilot.pause()
            assert said(app) == ["finish first: add a job or degree (press 2)"]

    drive(scenario)


@pytest.mark.parametrize("size", [(160, 50), (80, 24)])
def test_postings_stay_in_reach_under_the_message(
    seeded_cache: Path, size: tuple[int, int]
) -> None:
    """Catches a message in place of the list, or one that leaves it no line on a small
    terminal or pushes the tabs off its top: postings pasted earlier are the user's, and must
    open, be read and go."""
    opener = RecordingOpener()
    session = bare(make_session(seeded_cache, opener=opener), stories=False)
    owner = session.profile.profile_id
    for text in (STRONG, BAD):
        session.jobs.add(text, profile_id=owner, mode=Mode.DEEP, now=NOW, url=LINK)
    app = LazyApplyApp(session)

    async def scenario() -> None:
        async with app.run_test(size=size, notifications=True) as pilot:
            await go(pilot, Tab.DASHBOARD)
            listing = app.screen.query_one("#jobs", OptionList)
            assert "Almost there." in block(app)
            assert listing.option_count == 2
            assert listing.scrollable_content_region.height >= 2
            assert app.screen.max_scroll_y == 0
            await pilot.press("enter")
            assert "nothing to open yet" in said(app)[-1]
            await pilot.press("l")
            assert opener.calls == [("url", LINK)]
            await pilot.press("e")
            await pilot.pause()
            assert isinstance(app.screen, PasteScreen | PostingView)
            await pilot.press("escape")
            await pilot.press("escape")
            await pilot.pause()
            await pilot.press("D")
            await pilot.pause()
            await pilot.press("y")
            await pilot.pause()
            assert len(session.jobs.jobs(owner)) == 1

    drive(scenario)


def test_a_finished_dashboard_has_no_message(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches the new user's message in front of an owner who finished long ago."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            assert block(tabs.app) == ""
            assert rows(tabs.app) == ["no postings yet — press n to paste one"]

    drive(scenario)


def new_profile(tmp_path: Path) -> Path:
    """What ``init`` writes: a name and a way to be reached, and an empty evidence folder."""
    data = copy_of_example(tmp_path)
    for each in (data / "evidence").glob("*.md"):
        each.unlink()
    path = data / "profile.json"
    whole: dict[str, Any] = json.loads(path.read_text())
    kept = {key: whole[key] for key in ("profile_id", "name", "headline", "email")}
    path.write_text(json.dumps(kept))

    return data


async def write_story(pilot: Any, title: str) -> None:
    """A story in a new project of its own, saved with the key."""
    await pilot.press("a")
    await pilot.pause()
    await choose(pilot, "Side project")
    await choose(pilot, "new project")
    picker = pilot.app.screen
    picker.query_one("#new-name", Input).value = title
    picker.query_one("#new-year", Input).value = "2024"
    await pilot.press("enter")
    await pilot.pause()
    screen = pilot.app.screen
    screen.query_one("#e-field-0", Input).value = title
    box = screen.query_one("#e-field-1")
    assert isinstance(box, TextArea)
    box.text = "a tracker that works on a plane"
    await pilot.press("ctrl+s")
    await pilot.pause()


def test_a_new_users_whole_way(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a step that is done and not seen, a jump to the dashboard off a story still
    being written, and the notice said at every save after the first."""
    session = make_session(seeded_cache, opener=RecordingOpener(), data=new_profile(tmp_path))
    app = LazyApplyApp(session)

    async def scenario() -> None:
        async with app.run_test(size=SIZE, notifications=True) as pilot:
            await pilot.pause()
            assert app.current_mode == Tab.INFO
            await go(pilot, Tab.FACTS)
            app.screen.query_one("#add-education").press()  # type: ignore[attr-defined]  # a Button
            await wait_for(
                pilot, lambda: bool(app.screen.query("#f-education-0-degree")), "the new degree"
            )
            field(app.screen, "f-education-0-degree").value = "B.Sc. Physics"
            field(app.screen, "f-education-0-institution").value = "Technion"
            field(app.screen, "f-education-0-graduated").value = "2018-07"
            await pilot.press("ctrl+s")
            await wait_for(pilot, lambda: bool(app.session.profile.education), "the facts")
            assert READY not in said(app)
            await pilot.press("escape")
            await go(pilot, Tab.EVIDENCE)
            await write_story(pilot, "Habit tracker")
            await wait_for(pilot, lambda: READY in said(app), "the notice")
            assert app.current_mode == Tab.EVIDENCE
            assert SAVED in said(app)
            await pilot.press("escape")
            await write_story(pilot, "Film cameras")
            await wait_for(pilot, lambda: len(app.session.evidence) == 2, "the second story")
            assert said(app).count(READY) == 1
            await pilot.press("escape")
            await go(pilot, Tab.DASHBOARD)
            assert block(app) == ""
            await pilot.press("n")
            await pilot.pause()
            assert isinstance(app.screen, PasteScreen)

    drive(scenario)
