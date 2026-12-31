"""The evidence tab: the list, the form for the picked story, and what the form reads back."""

from __future__ import annotations

from pathlib import Path

from textual.pilot import Pilot
from textual.widgets import Input, TextArea

from evidence_fixtures import ANSWERS, TITLE, add_templated, pick, titles
from lazyapply_core.stories.file import Story, read_story_file
from lazyapply_core.tui.profile.evidence_list import EvidenceList
from lazyapply_core.tui.profile.evidence_menu import NOTE_HAND_EDITED
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.evidence_tab import EvidenceTab
from lazyapply_core.tui.profile.facts_menu import FieldError
from profile_fixtures import away_and_back, back_from_editor, on_profile, shown


def test_v_lists_the_stories_under_their_job_and_project(tmp_path: Path) -> None:
    """Catches a list with no group headings (three files read as one pile) and
    headings the owner can land on and 'pick'."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        rows = titles(screen)
        assert [t for t in rows if "\N{LOWER RIGHT PENCIL}" not in t] == [
            "Northwind Trading",
            "Orchid Labs",
            "Lazy Apply",
        ]
        assert any("Real-time trading dashboard" in t for t in rows)
        assert screen.query_one(EvidenceList).get_option_at_index(0).disabled
        assert EvidenceScreen.KEYS in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_templated_story_gets_one_box_per_question(tmp_path: Path) -> None:
    """Catches a form that shows the paragraph when the answers exist (the owner
    cannot work by question), and one that sizes every box alike."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        add_templated(path)
        await pilot.press("ctrl+r")
        await pilot.pause()
        tab = await pick(pilot, screen, TITLE)
        assert tab.query_one("#e-field-0", Input).value == TITLE
        areas = list(tab.query(TextArea))
        assert len(areas) == 5
        assert tab.query_one("#e-field-2", TextArea).text == ANSWERS["what you did"]
        tallest = max(areas, key=lambda box: box.styles.height.value if box.styles.height else 0)
        assert tallest.id == "e-field-2"
        assert tab.query_one("#e-field-2", TextArea).placeholder.startswith("e.g. listed every")
        assert "your part, not the team's" in shown(screen)
        assert tab.query_one("#e-field-3", Input).value == ANSWERS["tools"]

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_hand_written_story_is_title_tags_and_one_box(tmp_path: Path) -> None:
    """Catches a form that invents empty questions for a story that has none, or
    drops its tags."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        tab = await pick(pilot, screen, "Real-time trading dashboard")
        assert tab.query_one("#e-title", Input).value == "Real-time trading dashboard"
        assert tab.query_one("#e-tags", Input).value == "react, typescript, websockets, performance"
        assert len(tab.query(TextArea)) == 1
        assert NOTE_HAND_EDITED not in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_hand_edited_story_opens_as_one_box_with_the_note(tmp_path: Path) -> None:
    """Catches turning the answers back into prose on open, which would silently
    throw away a paragraph the owner rewrote in their editor."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = add_templated(path)
        file.write_text(file.read_text().replace("I led it", "I led it, with a rewrite", 1))
        await pilot.press("ctrl+r")
        await pilot.pause()
        tab = await pick(pilot, screen, TITLE)
        assert NOTE_HAND_EDITED in shown(screen)
        assert len(tab.query(TextArea)) == 1
        assert "with a rewrite" in tab.query_one(TextArea).text
        values = tab.values()
        assert isinstance(values, Story) and values.words is not None
        assert values.words.fields["role"] == "I led it"

    on_profile(tmp_path, scenario, tab="evidence")


def test_values_read_back_what_was_shown_and_dirty_follows_typing(tmp_path: Path) -> None:
    """Catches a dirty flag that is true on open (a clean leave would ask), or
    stays true after the typing is undone, or a form that does not read back
    the answers it showed."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = add_templated(path)
        await pilot.press("ctrl+r")
        await pilot.pause()
        tab = await pick(pilot, screen, TITLE)
        stored = read_story_file(file).stories[-1]
        assert tab.values() == stored
        assert not tab.dirty()
        box = tab.query_one("#e-field-6", TextArea)
        box.text = "typed"
        assert tab.dirty()
        box.text = ""
        assert not tab.dirty()
        tab.query_one("#e-field-0", Input).value = "  "
        assert tab.values() == FieldError("title", "Title: give the story a few words")
        assert tab.dirty()

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_hand_written_story_reads_back_unstamped_with_split_tags(tmp_path: Path) -> None:
    """Catches a single-box form that stamps a story it never had answers for, or
    keeps the comma-separated tags as one tag."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        tab = await pick(pilot, screen, "Real-time trading dashboard")
        stored = read_story_file(path.parent / "evidence" / "northwind.md").stories[0]
        assert tab.values() == stored
        tab.query_one("#e-tags", Input).value = " a, ,b ,"
        values = tab.values()
        assert isinstance(values, Story) and values.tags == ("a", "b") and values.words is None

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_broken_file_shows_its_error_and_o_opens_it(tmp_path: Path) -> None:
    """Catches a broken file the owner cannot see the reason for, and an `o` that
    reveals the folder when the file to fix is right there."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        broken = path.parent / "evidence" / "orchid.md"
        broken.write_text("---\ncompany: Orchid Labs\n---\n\n## Empty\n")
        await pilot.press("ctrl+r")
        await pilot.pause()
        rows = screen.query_one(EvidenceList)
        rows.highlighted = next(i for i, t in enumerate(titles(screen)) if "orchid.md" in t)
        rows.action_select()
        await pilot.pause()
        assert "empty body" in shown(screen)
        assert "Fix the file, then press ctrl+r (o opens it)." in shown(screen)
        await pilot.press("o")

    opener = on_profile(tmp_path, scenario, tab="evidence")
    assert opener.calls == [("open", str(tmp_path / "data" / "evidence" / "orchid.md"))]


def test_a_position_without_a_file_says_so_and_o_reveals_the_folder(tmp_path: Path) -> None:
    """Catches a gap row that opens a file which does not exist."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        (path.parent / "evidence" / "orchid.md").unlink()
        await pilot.press("ctrl+r")
        await pilot.pause()
        rows = screen.query_one(EvidenceList)
        rows.highlighted = next(i for i, t in enumerate(titles(screen)) if "orchid" in t)
        rows.action_select()
        await pilot.pause()
        assert "no evidence yet: press a" in shown(screen)
        await pilot.press("o")

    opener = on_profile(tmp_path, scenario, tab="evidence")
    assert opener.calls == [("reveal", str(tmp_path / "data" / "evidence"))]


def test_story_text_is_not_read_as_markup(tmp_path: Path) -> None:
    """Catches a story title or paragraph handed to a widget as markup: [b]x[/b]
    would print as bold x, and a stray bracket could crash the tab."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "northwind.md"
        file.write_text(
            file.read_text().replace("Real-time trading dashboard", "[b]Live[/b] board")
        )
        await pilot.press("ctrl+r")
        await pilot.pause()
        tab = await pick(pilot, screen, "[b]Live[/b] board")
        assert tab.query_one("#e-title", Input).value == "[b]Live[/b] board"
        assert any("[b]Live[/b] board" in t for t in titles(screen))

    on_profile(tmp_path, scenario, tab="evidence")


def test_back_from_the_editor_rereads_a_clean_form_and_keeps_typing(tmp_path: Path) -> None:
    """Catches a form that shows the old paragraph after an edit in the owner's
    editor, and one that rereads over typing: the owner's words would be lost."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "northwind.md"
        tab = await pick(pilot, screen, "Real-time trading dashboard")
        file.write_text(file.read_text().replace("Rebuilt the firm's", "Rebuilt the whole"))
        await back_from_editor(pilot)
        assert "Rebuilt the whole" in tab.query_one(TextArea).text
        tab.query_one(TextArea).text = "my typing"
        file.write_text(file.read_text().replace("Rebuilt the whole", "Rebuilt the lot"))
        await back_from_editor(pilot)
        assert tab.query_one(TextArea).text == "my typing"
        assert "northwind.md changed outside; ctrl+r to reload and drop your typing" in shown(
            screen
        )
        await pilot.press("ctrl+r")
        await pilot.pause()
        await pilot.press("y")
        await pilot.pause()
        assert "Rebuilt the lot" in screen.query_one(EvidenceTab).query_one(TextArea).text

    on_profile(tmp_path, scenario, tab="evidence")


def test_typing_survives_a_return_when_the_file_did_not_change(tmp_path: Path) -> None:
    """Catches a reread on every focus or screen resume: the leave-question's
    pop and the terminal regaining focus would wipe what the owner typed even
    though nothing on disk moved."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        tab = await pick(pilot, screen, "Real-time trading dashboard")
        tab.query_one(TextArea).text = "my typing"
        await back_from_editor(pilot)
        assert tab.query_one(TextArea).text == "my typing"
        await away_and_back(pilot)
        assert tab.query_one(TextArea).text == "my typing"

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_fixed_file_shows_its_story_after_ctrl_r(tmp_path: Path) -> None:
    """Catches a broken-file row matched by (path, title): its title is None, so
    after the fix the old error stays on screen."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "orchid.md"
        good = file.read_text()
        file.write_text("---\ncompany: Orchid Labs\n---\n\n## Empty\n")
        await pilot.press("ctrl+r")
        await pilot.pause()
        await pick(pilot, screen, "orchid.md")
        assert "empty body" in shown(screen)
        file.write_text(good)
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert "empty body" not in shown(screen)
        assert screen.query_one(EvidenceTab).query_one("#e-title", Input).value

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_company_with_no_usable_characters_shows_the_error_not_a_crash(tmp_path: Path) -> None:
    """Catches a reread that lets the parser's slug error escape: the owner
    saves their editor with company '!!!' and the whole app dies."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "northwind.md"
        await pick(pilot, screen, "Real-time trading dashboard")
        file.write_text(file.read_text().replace("company: Northwind Trading", "company: '!!!'"))
        await back_from_editor(pilot)
        assert "usable characters" in shown(screen)
        assert "Fix the file, then press ctrl+r" in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")
