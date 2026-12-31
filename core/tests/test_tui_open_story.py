"""A Facts save while a story is being worked on: it may not pull the file from under it."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from textual.widgets import Button, Input

from evidence_fixtures import pick
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.tui.profile.evidence_tab import EvidenceTab
from lazyapply_core.tui.tabs.names import Tab
from polish_fixtures import DASHBOARD, open_polish
from profile_fixtures import field, shown
from tabs_fixtures import Tabs, go
from tui_fixtures import drive

SIZE = (160, 50)
REFUSED = f'finish or leave "{DASHBOARD}" on Evidence first'
REFUSED_NEW = "finish or leave the new story on Evidence first"


def files(tabs: Tabs) -> dict[Path, bytes]:
    folder = tabs.profile_path.parent

    return {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}


async def type_in_the_story(pilot: Any, tabs: Tabs) -> None:
    await go(pilot, Tab.EVIDENCE)
    await pick(pilot, tabs.evidence, DASHBOARD)
    tabs.evidence.query_one("#e-tags", Input).value = "typed"


async def save_facts(pilot: Any, tabs: Tabs, change: Callable[[], None]) -> None:
    await go(pilot, Tab.FACTS)
    change()
    await pilot.pause()
    await pilot.press("ctrl+s")
    await tabs.settle(pilot)
    await pilot.pause()


def rename(tabs: Tabs, index: int = 0) -> None:
    field(tabs.facts, f"f-positions-{index}-company").value = "Harbor Pay"


def retitle(tabs: Tabs) -> None:
    field(tabs.facts, "f-positions-0-title").value = "Staff Engineer"


def delete(tabs: Tabs, index: int = 0) -> None:
    tabs.facts.query_one(f"#del-positions-{index}", Button).press()


@pytest.mark.parametrize("change", [rename, retitle, delete])
def test_a_save_that_would_move_the_open_story_is_refused(
    tmp_path: Path, seeded_cache: Path, change: Callable[[Tabs], None]
) -> None:
    """Catches a save that rewrites the file under half-typed work: saving the story would
    then be refused as changed outside, and the way on would drop the typing. Also catches
    "delete its stories too?" asked about a story that is being written."""
    tabs = Tabs(tmp_path, seeded_cache)
    before = files(tabs)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await type_in_the_story(pilot, tabs)
            await save_facts(pilot, tabs, lambda: change(tabs))
            assert tabs.app.screen is tabs.facts
            assert str(tabs.facts.query_one("#status").render()) == REFUSED  # type: ignore[attr-defined]
            assert files(tabs) == before
            assert tabs.facts.dirty()
            await go(pilot, Tab.EVIDENCE)
            assert tabs.evidence.query_one("#e-tags", Input).value == "typed"
            await pilot.press("ctrl+s")
            await tabs.settle(pilot)
            await go(pilot, Tab.FACTS)
            await pilot.press("ctrl+s")  # the story is finished, so now it goes through
            await pilot.pause()
            assert REFUSED not in str(tabs.facts.query_one("#status").render())  # type: ignore[attr-defined]

    drive(scenario)


@pytest.mark.parametrize("which", ["headline", "other job"])
def test_a_save_that_leaves_the_story_alone_goes_through(
    tmp_path: Path, seeded_cache: Path, which: str
) -> None:
    """Catches Facts locked whole while any story is open."""
    tabs = Tabs(tmp_path, seeded_cache)

    def change() -> None:
        if which == "headline":
            field(tabs.facts, "f-headline").value = "Staff Engineer"
        else:
            rename(tabs, index=1)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await type_in_the_story(pilot, tabs)
            await save_facts(pilot, tabs, change)
            assert not tabs.facts.dirty()
            assert tabs.evidence.dirty()

    drive(scenario)
    saved = load_profile(tabs.profile_path)
    assert saved.headline == "Staff Engineer" or saved.positions[1].company == "Harbor Pay"


def test_an_open_polish_holds_its_file_with_nothing_typed(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a check that asks the form for typing: accepting the draft writes the file as
    it was when ``p`` was pressed, and would be refused after a rename."""
    tabs = Tabs(tmp_path, seeded_cache)
    before = files(tabs)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await pick(pilot, tabs.evidence, DASHBOARD)
            await open_polish(pilot)
            await save_facts(pilot, tabs, lambda: rename(tabs))
            assert REFUSED in shown(tabs.facts)

    drive(scenario)
    assert files(tabs) == before


@pytest.mark.parametrize("typed", [("x",), ()], ids=["typed", "blank"])
@pytest.mark.parametrize("gone", [False, True], ids=["renamed", "deleted"])
def test_a_new_story_with_no_file_holds_its_job(
    tmp_path: Path, seeded_cache: Path, typed: tuple[str, ...], gone: bool
) -> None:
    """Catches a check by file alone: the story has none yet, and would be filed under the
    name its job had before. Also catches a check that asks for typing: the job is copied when
    it is chosen, so a blank form is filed under the old name just the same."""
    tabs = Tabs(tmp_path, seeded_cache)
    (tabs.profile_path.parent / "evidence" / "orchid.md").unlink()
    before = files(tabs)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await pilot.press("a")
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("down", "enter")
            await pilot.pause()
            pending = tabs.evidence.query_one(EvidenceTab).pending
            assert pending is not None and pending.heading == "Orchid Labs"
            await pilot.press(*typed, "escape")
            await save_facts(
                pilot, tabs, lambda: delete(tabs, 1) if gone else rename(tabs, index=1)
            )
            assert REFUSED_NEW in shown(tabs.facts)
            assert files(tabs) == before

    drive(scenario)


def test_a_story_only_looked_at_follows_the_rename(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a refusal over a story nobody touched, and a form left on the old file: its
    next save would be refused as changed outside."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await pick(pilot, tabs.evidence, DASHBOARD)
            await save_facts(pilot, tabs, lambda: rename(tabs))
            assert not tabs.facts.dirty()
            await go(pilot, Tab.EVIDENCE)
            story_file = tabs.evidence.query_one(EvidenceTab).story_file
            assert story_file is not None and story_file.front["company"] == "Harbor Pay"

    drive(scenario)


def status(tabs: Tabs) -> str:
    return str(tabs.facts.query_one("#status").render())  # type: ignore[attr-defined]  # a Static


def test_the_refusal_goes_when_the_story_is_finished(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a refusal that outlives its cause: the story is saved, and Facts still says to
    finish it until the next ctrl+s. Also catches one cleared by any visit to the tab, while
    the story is still open, and a clear that rebuilds the form and drops the typing."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await type_in_the_story(pilot, tabs)
            await save_facts(pilot, tabs, lambda: rename(tabs))
            await go(pilot, Tab.EVIDENCE)
            await go(pilot, Tab.FACTS)
            assert status(tabs) == REFUSED
            await go(pilot, Tab.EVIDENCE)
            await pilot.press("ctrl+s")
            await tabs.settle(pilot)
            await go(pilot, Tab.FACTS)
            assert status(tabs) == ""
            assert field(tabs.facts, "f-positions-0-company").value == "Harbor Pay"

    drive(scenario)


def test_opening_the_tab_keeps_a_message_about_a_field(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a tab that clears whatever its status line says when it opens: the reason a
    save was refused would go while the field is still wrong."""
    tabs = Tabs(tmp_path, seeded_cache)

    def spoil() -> None:
        field(tabs.facts, "f-email").value = "nonsense"

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await type_in_the_story(pilot, tabs)
            await save_facts(pilot, tabs, lambda: rename(tabs))
            assert status(tabs) == REFUSED
            await save_facts(pilot, tabs, spoil)
            said = status(tabs)
            assert "Email" in said
            await go(pilot, Tab.EVIDENCE)
            await pilot.press("ctrl+s")
            await tabs.settle(pilot)
            await go(pilot, Tab.FACTS)
            assert status(tabs) == said

    drive(scenario)
