"""Leaving with typing that is nowhere else: the question ``q`` asks, and dropping a new story."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from textual.widgets import Input, TextArea

from evidence_fixtures import pick
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile.evidence_tab import EvidenceTab
from lazyapply_core.tui.profile.polish_questions import QuestionBoxes
from lazyapply_core.tui.tabs.names import Tab
from polish_fixtures import DASHBOARD, open_polish
from profile_fixtures import field, shown
from tabs_fixtures import Tabs, go
from tui_fixtures import drive

SIZE = (160, 50)


async def new_story(pilot: Any, tabs: Tabs) -> None:
    """``a``, the first template, its first job: a form with no file."""
    await pilot.press("a")
    await pilot.pause()
    await pilot.press("enter")
    await pilot.pause()
    await pilot.press("enter")
    await pilot.pause()
    assert tabs.evidence.query_one(EvidenceTab).pending is not None


def question(tabs: Tabs) -> str:
    screen = tabs.app.screen
    assert isinstance(screen, Confirm)

    return shown(screen)


@pytest.mark.parametrize("tab", list(Tab))
@pytest.mark.parametrize("key", ["q", "ctrl+q"])
def test_a_quit_with_nothing_typed_is_at_once(
    tmp_path: Path, seeded_cache: Path, tab: Tab, key: str
) -> None:
    """Catches ``q`` bound on the dashboard alone, and a question asked of everybody."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, tab)
            assert tabs.app.is_running
            await pilot.press(key)
            await pilot.pause()
            assert tabs.app._exit

    drive(scenario)


def test_a_quit_names_every_place_with_typing(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a question that looks at the open tab only: what is about to be lost is on
    tabs that are not showing. And a "no" that quits, or empties a form."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await pick(pilot, tabs.evidence, DASHBOARD)
            tabs.evidence.query_one("#e-title", Input).value = "Half a title"
            await go(pilot, Tab.FACTS)
            field(tabs.facts, "f-headline").value = "Half a head"
            await go(pilot, Tab.DASHBOARD)
            await pilot.press("q")
            await pilot.pause()
            assert (
                f'Quit without saving? Unsaved typing: Facts, Evidence ("{DASHBOARD}").'
                in question(tabs)
            )
            await pilot.press("n")
            await pilot.pause()
            assert tabs.app.screen is tabs.app.tabs[Tab.DASHBOARD]
            assert not tabs.app._exit
            assert field(tabs.facts, "f-headline").value == "Half a head"
            assert tabs.evidence.query_one("#e-title", Input).value == "Half a title"
            await pilot.press("q", "y")
            await pilot.pause()
            assert tabs.app._exit

    drive(scenario)


def test_ctrl_q_in_a_field_asks_once(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches the key that works inside a field skipping the question, and an impatient
    second press laying a second question over the first."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.FACTS)
            box = field(tabs.facts, "f-headline")
            box.focus()
            await pilot.press("x", "ctrl+q")
            await pilot.pause()
            await pilot.press("ctrl+q")
            await pilot.pause()
            assert "Unsaved typing: Facts." in question(tabs)
            await pilot.press("n")
            await pilot.pause()
            assert tabs.app.screen is tabs.facts
            assert tabs.facts.focused is box
            await pilot.press("ctrl+q")  # and it can be asked again
            await pilot.pause()
            assert isinstance(tabs.app.screen, Confirm)

    drive(scenario)


def test_an_answer_typed_on_a_polish_is_unsaved(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches answers forgotten because the form under them is clean, and a draft nobody
    touched taken for typing."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await pick(pilot, tabs.evidence, DASHBOARD)
            screen = await open_polish(pilot)
            await pilot.pause()
            assert not screen.dirty()
            assert "•" not in tabs.bar()
            screen.query_one(QuestionBoxes).query(TextArea).first().focus()
            await pilot.press("x", "escape")
            await pilot.pause()
            assert screen.dirty()
            assert "3 Evidence •" in tabs.bar()
            await go(pilot, Tab.DASHBOARD)
            await pilot.press("q")
            await pilot.pause()
            assert f'Unsaved typing: Evidence ("{DASHBOARD}").' in question(tabs)

    drive(scenario)


def test_a_new_story_can_be_dropped(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a new story with no way out: with no other row to pick, the form would stay
    and every quit would ask about it."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await new_story(pilot, tabs)
            await pilot.press("H", "a", "l", "f", "ctrl+r")
            await pilot.pause()
            assert "drop your changes to the new story?" in question(tabs)
            await pilot.press("n")
            await pilot.pause()
            form = tabs.evidence.query_one(EvidenceTab)
            assert form.pending is not None and form.dirty()
            assert "3 Evidence •" in tabs.bar()
            await pilot.press("ctrl+r", "y")
            await pilot.pause()
            await pilot.pause()
            assert form.pending is None and not form.dirty()
            assert "•" not in tabs.bar()

    drive(scenario)


def test_a_dropped_draft_takes_its_dot_along(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches dots counted only when a form changes: the polish closes and nothing is typed
    any more, but no form said so, and the bar warned of typing that was gone."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await pick(pilot, tabs.evidence, DASHBOARD)
            await open_polish(pilot)
            await pilot.press("e", "x")
            await pilot.pause()
            assert "3 Evidence •" in tabs.bar()
            await pilot.press("escape", "escape")
            await pilot.pause()
            assert isinstance(tabs.app.screen, Confirm)
            await pilot.press("y")
            await tabs.settle(pilot)
            await pilot.pause()
            assert tabs.app.screen is tabs.evidence
            assert "•" not in tabs.bar()

    drive(scenario)


def test_a_reload_asks_before_it_drops_typing(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches ``ctrl+r`` dropping what is typed in a saved story without a word: the bar sends
    the user to that key when their stories are not in use yet, not to undo their work."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await pick(pilot, tabs.evidence, DASHBOARD)
            tags = tabs.evidence.query_one("#e-tags", Input)
            stored = tags.value
            tags.value = "typed"
            await pilot.press("ctrl+r")
            await pilot.pause()
            assert f'drop your changes to "{DASHBOARD}"?' in question(tabs)
            await pilot.press("n")
            await pilot.pause()
            assert tabs.evidence.query_one("#e-tags", Input).value == "typed"
            await pilot.press("ctrl+r")
            await pilot.pause()
            await pilot.press("y")
            await pilot.pause()
            assert tabs.evidence.query_one("#e-tags", Input).value == stored

    drive(scenario)
