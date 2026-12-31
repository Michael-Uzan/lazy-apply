"""The facts save also rewrites the evidence files of the positions it changed."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest
from textual.pilot import Pilot
from textual.widgets import Button

from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.tui.profile.evidence_list import EvidenceList
from lazyapply_core.tui.profile.evidence_menu import NO_POSITION
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.facts_screen import FactsScreen
from lazyapply_core.tui.tabs.names import Tab
from profile_fixtures import SAVED, field, on_profile, shown
from tabs_fixtures import go

NO_FILE = "no evidence file for this job yet"


def _evidence(path: Path, name: str) -> Path:
    return path.parent / "evidence" / name


def test_a_new_title_rewrites_the_role_in_the_same_save(tmp_path: Path) -> None:
    """Catches a facts save that writes profile.json alone: the evidence file would keep
    saying the old role and the CV would be built from two different jobs."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        file = _evidence(path, "northwind.md")
        before = file.read_text()
        field(screen, "f-positions-0-title").value = "Staff Engineer"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert load_profile(path).positions[0].title == "Staff Engineer"
        assert file.read_text() == before.replace(
            "role: Senior Full-Stack Engineer", "role: Staff Engineer"
        )
        assert SAVED in shown(screen)

    on_profile(tmp_path, scenario)


def test_a_renamed_company_keeps_its_stories_on_screen(tmp_path: Path) -> None:
    """Catches a screen that flags the renamed position as having no evidence file because
    it still counts the evidence it loaded at start-up."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        field(screen, "f-positions-0-company").value = "Northwind Group"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert "company: Northwind Group" in _evidence(path, "northwind.md").read_text()
        assert NO_FILE not in shown(screen)

    on_profile(tmp_path, scenario)


def test_a_failure_in_the_group_leaves_profile_and_files_as_they_were(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a save that writes profile.json first and the files after: the second
    replace failing would leave the profile saying one thing and the files another."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        files = [path, _evidence(path, "northwind.md"), _evidence(path, "orchid.md")]
        before = [each.read_bytes() for each in files]
        field(screen, "f-positions-0-title").value = "Staff Engineer"
        field(screen, "f-positions-1-title").value = "Principal Engineer"
        real_replace, calls = os.replace, []

        def flaky(source: Any, target: Any) -> None:
            calls.append(1)
            if len(calls) == 2:
                raise OSError("disk went away")
            real_replace(source, target)

        monkeypatch.setattr(os, "replace", flaky)
        await pilot.press("ctrl+s")
        await pilot.pause()
        monkeypatch.undo()
        assert [each.read_bytes() for each in files] == before
        assert "not saved" in shown(screen)
        assert field(screen, "f-positions-0-title").value == "Staff Engineer"

    on_profile(tmp_path, scenario)


def test_a_file_changed_while_the_question_waits_refuses_the_whole_save(tmp_path: Path) -> None:
    """Catches a save that checks profile.json's fingerprint only: an editor change to a
    planned file, made while the delete question is open, would be written over."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        orchid = _evidence(path, "orchid.md")
        field(screen, "f-positions-1-title").value = "Principal Engineer"
        screen.query_one("#del-positions-0", Button).press()
        await pilot.pause()
        await pilot.press("ctrl+s")
        await pilot.pause()
        orchid.write_text(orchid.read_text() + "\nedited outside\n")
        everything = {each: each.read_bytes() for each in (path, orchid)}
        northwind = _evidence(path, "northwind.md")
        everything[northwind] = northwind.read_bytes()
        await pilot.press("y")
        await pilot.pause()
        assert {each: each.read_bytes() for each in everything} == everything
        assert "orchid.md changed since it was opened" in shown(screen)

    on_profile(tmp_path, scenario)


async def _delete_northwind(pilot: Pilot[None], screen: FactsScreen) -> None:
    screen.query_one("#del-positions-0", Button).press()
    await pilot.pause()
    await pilot.press("ctrl+s")
    await pilot.pause()


def test_deleting_a_position_asks_and_y_deletes_its_file_in_the_same_group(
    tmp_path: Path,
) -> None:
    """Catches a save that deletes the file without asking, or asks and then forgets the
    answer: the owner's stories are the only copy."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        await _delete_northwind(pilot, screen)
        assert "delete its stories too?" in shown(screen.app.screen)
        assert _evidence(path, "northwind.md").exists()
        await pilot.press("y")
        await pilot.pause()
        assert not _evidence(path, "northwind.md").exists()
        assert [each.company for each in load_profile(path).positions] == ["Orchid Labs"]

    on_profile(tmp_path, scenario)


def test_n_keeps_the_file_and_saves_the_profile(tmp_path: Path) -> None:
    """Catches an answer of no that cancels the save: the owner could then never delete a
    position and keep its stories; and an evidence tab not refreshed, which would not
    warn that the kept file has no position."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        await _delete_northwind(pilot, screen)
        await pilot.press("n")
        await pilot.pause()
        assert _evidence(path, "northwind.md").exists()
        assert [each.company for each in load_profile(path).positions] == ["Orchid Labs"]
        await go(pilot, Tab.EVIDENCE)
        evidence = pilot.app.screen
        assert isinstance(evidence, EvidenceScreen)
        rows = evidence.query_one(EvidenceList)._rows.values()
        assert any(row.problem == NO_POSITION and row.path.name == "northwind.md" for row in rows)

    on_profile(tmp_path, scenario)


def test_esc_cancels_the_save_and_keeps_the_form(tmp_path: Path) -> None:
    """Catches an esc that is read as no: the profile would be saved without the position
    the owner only meant to think about."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        before = path.read_bytes()
        await _delete_northwind(pilot, screen)
        await pilot.press("escape")
        await pilot.pause()
        assert path.read_bytes() == before
        assert _evidence(path, "northwind.md").exists()
        assert not screen.query("#f-positions-2-company")
        assert len(screen.query("#del-positions-0")) == 1
        assert SAVED not in shown(screen)

    on_profile(tmp_path, scenario)


def test_a_rewrite_the_parser_would_reject_is_said_on_screen(tmp_path: Path) -> None:
    """Catches a refusal that is raised but never shown: the owner would press ctrl+s and
    see nothing happen. A key the front matter spells with a quote the rewrite cannot
    replace in place is the case; the file and profile.json stay as they were."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        file = _evidence(path, "northwind.md")
        file.write_text(file.read_text().replace("role: Senior", "role: >-\n  Senior", 1))
        before = [path.read_bytes(), file.read_bytes()]
        field(screen, "f-positions-0-title").value = "Staff Engineer"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert [path.read_bytes(), file.read_bytes()] == before
        assert "not saved: northwind.md" in shown(screen)

    on_profile(tmp_path, scenario)


@pytest.mark.parametrize("typed", [False, True], ids=["clean", "typed"])
def test_the_flag_follows_the_evidence_folder(tmp_path: Path, typed: bool) -> None:
    """Catches a flag worked out only when profile.json changes: the story is written, and its
    job still says it has none. Also catches a form rebuilt to redraw the flag, which would
    drop typing."""

    async def scenario(pilot: Pilot[None], screen: FactsScreen, path: Path) -> None:
        file = _evidence(path, "orchid.md")
        text = file.read_text()
        box = field(screen, "f-headline")
        if typed:
            box.value = "Half typed"
        file.unlink()
        for _ in range(2):  # a second look must not flag it twice
            await go(pilot, Tab.EVIDENCE)
            await go(pilot, Tab.FACTS)
            assert shown(screen).count(NO_FILE) == 1

        file.write_text(text)
        await go(pilot, Tab.EVIDENCE)
        await go(pilot, Tab.FACTS)
        assert NO_FILE not in shown(screen)
        assert field(screen, "f-headline") is box
        assert screen.dirty() is typed

    on_profile(tmp_path, scenario)
