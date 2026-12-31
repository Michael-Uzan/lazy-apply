"""Facts and Evidence as two screens: what one must still know of the other."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from textual.pilot import Pilot
from textual.widgets import Button

from evidence_fixtures import add_templated, titles
from lazyapply_core.tui.profile.evidence_list import EvidenceList
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.facts_screen import FactsScreen
from lazyapply_core.tui.tabs.names import Tab
from profile_fixtures import back_from_editor, edit_file, field, on_profile, shown
from tabs_fixtures import go


def test_evidence_lists_a_job_saved_on_facts(tmp_path: Path) -> None:
    """Catches an evidence list drawn from the session's profile: a job saved a moment ago
    would be missing from it until the reload is done, and for good when it fails."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        pilot.app.reloads.request = lambda session: None  # type: ignore[attr-defined]  # no reload comes
        screen.query_one("#add-positions", Button).press()
        await pilot.pause()
        for name, value in (
            ("company", "Harbor Pay"),
            ("title", "Engineer"),
            ("start", "2016-01"),
            ("end", "2017-12"),
        ):
            field(screen, f"f-positions-2-{name}").value = value
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert all(each.company != "Harbor Pay" for each in screen._session.profile.positions)

        await go(pilot, Tab.EVIDENCE)
        evidence = pilot.app.screen
        assert isinstance(evidence, EvidenceScreen)
        assert any("Harbor Pay" in row for row in titles(evidence))

    on_profile(tmp_path, scenario)


def test_evidence_falls_back_to_the_profile_in_use(tmp_path: Path) -> None:
    """Catches a tab that dies, or lists no job, while profile.json is broken: the stories
    are not what is broken."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        path.write_text("{ not json")
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert any("Orchid Labs" in row for row in titles(screen))

    on_profile(tmp_path, scenario, tab="evidence")


def test_only_the_open_screen_checks_on_focus(tmp_path: Path) -> None:
    """Catches two screens answering one return from the editor: two reloads asked for, and
    a notice about a tab that is not showing."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        pilot.app.action_tab(Tab.FACTS)  # type: ignore[attr-defined]
        await pilot.pause()
        asked: list[object] = []
        pilot.app.reloads.request = asked.append  # type: ignore[attr-defined]  # a recorder
        before = titles(screen)
        add_templated(path)
        await back_from_editor(pilot)
        assert len(asked) == 1
        assert titles(screen) == before
        pilot.app.action_tab(Tab.EVIDENCE)  # type: ignore[attr-defined]
        await pilot.pause()
        assert titles(screen) != before  # and it catches up when it is opened again

    on_profile(tmp_path, scenario, tab="evidence")


def test_unsaved_facts_survive_a_reload(tmp_path: Path) -> None:
    """Catches a hand-over that redraws the form: facts typed while a story was being made
    searchable would be gone when it is done."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        field(screen, "f-headline").value = "Typed"
        profile = screen._session.profile.model_copy(update={"headline": "Reloaded"})
        screen.use(replace(screen._session, profile=profile))
        await pilot.pause()
        assert field(screen, "f-headline").value == "Typed"
        assert screen.dirty()

    on_profile(tmp_path, scenario)


def test_a_change_seen_while_facts_was_covered_keeps_the_typing(tmp_path: Path) -> None:
    """Catches a tab that rereads its file on every return, over unsaved typing."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        field(screen, "f-headline").value = "Typed"
        pilot.app.action_tab(Tab.EVIDENCE)  # type: ignore[attr-defined]
        await pilot.pause()
        edit_file(path, headline="Outside")
        await back_from_editor(pilot)
        pilot.app.action_tab(Tab.FACTS)  # type: ignore[attr-defined]
        await pilot.pause()
        assert field(screen, "f-headline").value == "Typed"
        assert "ctrl+r to reload and drop your typing" in shown(screen)

    on_profile(tmp_path, scenario)


def test_the_story_keys_do_nothing_on_facts(tmp_path: Path) -> None:
    """Catches the two screens sharing one list of keys: ``p`` on Facts would polish a story
    nobody can see."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        await pilot.press("a", "D", "p", "u")
        await pilot.pause()
        assert pilot.app.screen is screen

    on_profile(tmp_path, scenario)


def test_coming_back_to_evidence_leaves_the_focus_where_it_was(tmp_path: Path) -> None:
    """Catches a return that always goes to the list: the box being typed in would lose the
    cursor, and the next letters would be keys."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        rows = screen.query_one(EvidenceList)
        assert screen.focused is rows
        rows.highlighted = 1
        rows.action_select()
        await pilot.pause()
        box = screen.query_one("#e-title")
        box.focus()
        await pilot.pause()
        pilot.app.action_tab(Tab.FACTS)  # type: ignore[attr-defined]
        await pilot.pause()
        pilot.app.action_tab(Tab.EVIDENCE)  # type: ignore[attr-defined]
        await pilot.pause()
        assert screen.focused is box

    on_profile(tmp_path, scenario, tab="evidence")
