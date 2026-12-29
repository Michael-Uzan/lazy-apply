"""Saving, adding and deleting stories on the evidence tab, driven by Textual's pilot."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from textual.pilot import Pilot
from textual.widgets import Input, OptionList, Static, TextArea

from evidence_fixtures import (
    DRAFT,
    DRAFT_TAGS,
    TITLE,
    add_polished,
    add_templated,
    pick,
    titles,
)
from lazyapply_core.ingest.parser import parse_evidence
from lazyapply_core.stories.file import read_story_file
from lazyapply_core.stories.polished import polish_state
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile.evidence_list import EvidenceList
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.evidence_tab import EvidenceTab
from lazyapply_core.tui.profile.field_flags import BAD
from lazyapply_core.tui.profile.template_picker import TemplatePicker
from profile_fixtures import SAVED, away_and_back, back_from_editor, field, on_profile, shown

DASHBOARD = "Real-time trading dashboard"


async def _choose(pilot: Pilot[None], label: str) -> None:
    """Pick the row of the open picker whose text holds ``label``."""
    options = pilot.app.screen.query_one("#pick-list", OptionList)
    index = next(
        i
        for i in range(options.option_count)
        if label in str(options.get_option_at_index(i).prompt)
    )
    options.highlighted = index
    options.action_select()
    await pilot.pause()


async def _type(pilot: Pilot[None], screen: EvidenceScreen, dom_id: str, text: str) -> None:
    box = screen.query_one(f"#{dom_id}")
    if isinstance(box, TextArea):
        box.text = text
    else:
        assert isinstance(box, Input)
        box.value = text
    await pilot.pause()


@pytest.fixture
def saved_messages(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """One entry per ProfileSaved the app received."""
    seen: list[bool] = []

    def on_profile_saved(self: LazyApplyApp, message: Any) -> None:
        seen.append(True)

    monkeypatch.setattr(LazyApplyApp, "on_profile_saved", on_profile_saved, raising=False)

    return seen


def test_ctrl_s_changes_only_the_edited_story(tmp_path: Path, saved_messages: list[bool]) -> None:
    """Catches a save that rewrites the whole file (every other story would move), one that
    changes the paragraph but not the answers block (the form would later show stale answers),
    and one that forgets to say when the change applies or to tell the app."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = add_templated(path)
        await pilot.press("ctrl+r")
        await pilot.pause()
        await pick(pilot, screen, TITLE)
        before = file.read_text()
        await _type(pilot, screen, "e-field-2", "rebuilt every variant by hand")
        await pilot.press("ctrl+s")
        await pilot.pause()
        after = file.read_text()
        assert before.split("## " + TITLE)[0] == after.split("## " + TITLE)[0]
        assert "rebuilt every variant by hand" in after.split("## " + TITLE)[1]
        assert "listed every variant" not in after
        story = read_story_file(file).stories[-1]
        assert story.words is not None and story.words.fields["what you did"] == (
            "rebuilt every variant by hand"
        )
        assert SAVED in shown(screen)
        assert saved_messages == [True]

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_second_save_and_a_return_from_the_editor_do_not_call_our_own_save_a_change(
    tmp_path: Path,
) -> None:
    """Catches a pane that keeps the fingerprint from before the save: the second ctrl+s
    would be refused, and the focus check would call the owner's own save an outside edit."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "northwind.md"
        await pick(pilot, screen, DASHBOARD)
        await _type(pilot, screen, "e-tags", "react, once")
        await pilot.press("ctrl+s")
        await pilot.pause()
        await back_from_editor(pilot)
        assert "changed outside" not in shown(screen)
        await _type(pilot, screen, "e-tags", "react, twice")
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert "twice" in file.read_text()
        assert "not saved" not in shown(screen) and "changed since" not in shown(screen)
        assert not screen.query_one(EvidenceTab).dirty()

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_blank_title_is_flagged_and_nothing_is_written(tmp_path: Path) -> None:
    """Catches a save that writes an untitled story (the parser then reads the paragraph as
    the previous story's), and one that reports the problem without marking the box."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "northwind.md"
        before = file.read_bytes()
        await pick(pilot, screen, DASHBOARD)
        await _type(pilot, screen, "e-title", "  ")
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert "Title: give the story a few words" in shown(screen)
        assert screen.query_one("#e-title").has_class(BAD)
        assert file.read_bytes() == before

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_title_the_file_refuses_marks_the_title_box(tmp_path: Path) -> None:
    """Catches a refusal shown only as text: the parser's `duplicate block title` names a
    field, and the owner needs to see which box it is."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        await pick(pilot, screen, DASHBOARD)
        await _type(pilot, screen, "e-title", "GraphQL federation across four services")
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert screen.query_one("#e-title").has_class(BAD)
        assert "duplicate" in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_file_changed_in_the_editor_is_refused_untouched(tmp_path: Path) -> None:
    """Catches a save that overwrites what the owner just wrote in their editor: the
    fingerprint is the only thing standing between this tab and their edit."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "northwind.md"
        await pick(pilot, screen, DASHBOARD)
        await _type(pilot, screen, "e-tags", "mine")
        file.write_text(file.read_text().replace("Rebuilt the firm's", "Rebuilt the whole"))
        outside = file.read_bytes()
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert "northwind.md changed since it was opened" in shown(screen)
        assert "reload to see it. Press ctrl+r" not in shown(screen)
        assert file.read_bytes() == outside

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_hand_story_opened_and_left_untouched_is_clean_and_unwrapped(tmp_path: Path) -> None:
    """Catches a form that shows the file's hard line breaks (the owner edits a ragged
    column), and a dirty flag that treats the unwrapping as typing: esc would ask a question
    about changes nobody made."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        tab = await pick(pilot, screen, DASHBOARD)
        text = tab.query_one("#e-paragraph", TextArea).text
        assert "\n" not in text.strip() and "Rebuilt the firm's trading dashboard" in text
        assert not tab.dirty()
        await pilot.press("escape")
        await pilot.pause()
        assert pilot.app.screen is not screen
        assert not isinstance(pilot.app.screen, Confirm)

    on_profile(tmp_path, scenario, tab="evidence")


def test_add_a_story_to_a_job_with_a_file(tmp_path: Path, saved_messages: list[bool]) -> None:
    """Catches a new story that makes a second file for a job that has one, that asks the owner
    for a company or dates the profile already holds, and one that is listed before it is
    saved."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "northwind.md"
        before = file.read_text()
        front_before = read_story_file(file).front
        count = len(titles(screen))
        await pilot.press("a")
        await pilot.pause()
        assert isinstance(pilot.app.screen, TemplatePicker)
        await _choose(pilot, "High-impact work")
        await _choose(pilot, "Northwind Trading")
        assert not isinstance(pilot.app.screen, TemplatePicker)
        assert "new story \N{EM DASH} not saved yet" in shown(screen)
        assert len(titles(screen)) == count
        tab = screen.query_one(EvidenceTab)
        assert [box.id for box in tab.query(Input)] == ["e-field-0", "e-field-3"]
        await _type(pilot, screen, "e-field-0", "Checkout speed-up")
        await _type(pilot, screen, "e-field-2", "cut the bundle in half")
        await pilot.press("ctrl+s")
        await pilot.pause()
        text = file.read_text()
        assert text.startswith(before.rstrip()) and "## Checkout speed-up" in text
        assert read_story_file(file).front == front_before
        assert len(titles(screen)) == count + 1
        assert not tab.dirty()
        assert saved_messages == [True]

    on_profile(tmp_path, scenario, tab="evidence")


def test_add_a_story_to_a_job_without_a_file_copies_the_hard_facts(tmp_path: Path) -> None:
    """Catches a new job file with no front matter (it parses as nothing) or with dates typed
    by hand instead of the profile's, and one readable by other accounts."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        (path.parent / "evidence" / "orchid.md").unlink()
        await pilot.press("ctrl+r")
        await pilot.pause()
        await pilot.press("a")
        await pilot.pause()
        await _choose(pilot, "High-impact work")
        await _choose(pilot, "Orchid Labs")
        await _type(pilot, screen, "e-field-0", "Data migration")
        await _type(pilot, screen, "e-field-2", "moved ten years of records")
        await pilot.press("ctrl+s")
        await pilot.pause()
        made = path.parent / "evidence" / "orchid-labs.md"
        parsed = parse_evidence(made.read_text(), source_file=made.name)
        assert parsed[0].title == "Data migration"
        front = read_story_file(made).front
        assert front == {
            "company": "Orchid Labs",
            "role": "Software Engineer",
            "start": "2018-09",
            "end": "2022-02",
        }
        assert made.stat().st_mode & 0o777 == 0o600

    on_profile(tmp_path, scenario, tab="evidence")


def test_add_a_side_project_with_a_new_project(tmp_path: Path) -> None:
    """Catches a project file with no name or kind (it would list as a job), a bare link left
    bare, and a picker that cannot make a project the list does not have yet."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        await pilot.press("a")
        await pilot.pause()
        await _choose(pilot, "Side project")
        await _choose(pilot, "new project")
        picker = pilot.app.screen
        picker.query_one("#new-name", Input).value = "Habit Tracker"
        picker.query_one("#new-year", Input).value = "2024"
        picker.query_one("#new-link", Input).value = "github.com/dana/habits"
        await pilot.press("enter")
        await pilot.pause()
        assert not isinstance(pilot.app.screen, TemplatePicker)
        await _type(pilot, screen, "e-field-0", "Offline habits")
        await _type(pilot, screen, "e-field-1", "a tracker that works on a plane")
        await pilot.press("ctrl+s")
        await pilot.pause()
        made = path.parent / "evidence" / "habit-tracker.md"
        front = read_story_file(made).front
        assert front["kind"] == "project" and front["year"] == 2024
        assert front["links"] == {"Link": "https://github.com/dana/habits"}
        assert any("Habit Tracker" in t for t in titles(screen))

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_new_project_named_like_a_job_file_is_refused_at_the_name(tmp_path: Path) -> None:
    """Catches a project that silently becomes a second story in a job's file, and a refusal
    the owner has to guess the box of."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        await pilot.press("a")
        await pilot.pause()
        await _choose(pilot, "Side project")
        await _choose(pilot, "new project")
        picker = pilot.app.screen
        picker.query_one("#new-name", Input).value = "Northwind"
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(pilot.app.screen, TemplatePicker)
        assert "Name: a file named northwind.md already exists" in shown(pilot.app.screen)
        assert picker.query_one("#new-name").has_class(BAD)
        assert "http" not in shown(picker)

    on_profile(tmp_path, scenario, tab="evidence")


def test_esc_closes_the_picker_at_any_step(tmp_path: Path) -> None:
    """Catches a picker that traps the owner after the first choice."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        await pilot.press("a")
        await pilot.pause()
        await _choose(pilot, "High-impact work")
        await pilot.press("escape")
        await pilot.pause()
        assert pilot.app.screen is screen
        assert not screen.query_one(EvidenceTab).dirty()

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_letter_typed_into_a_story_is_text_not_a_command(tmp_path: Path) -> None:
    """Catches `a` and `D` bound where a story's own box is: typing "add" would open the
    picker, and a capital D would ask to delete the story being written."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        tab = await pick(pilot, screen, DASHBOARD)
        tab.query_one("#e-title", Input).focus()
        await pilot.press("a", "D")
        await pilot.pause()
        assert pilot.app.screen is screen
        assert tab.query_one("#e-title", Input).value.endswith("aD")

    on_profile(tmp_path, scenario, tab="evidence")


def test_delete_asks_by_title_and_removes_only_that_story(
    tmp_path: Path, saved_messages: list[bool]
) -> None:
    """Catches a delete with no question, one that removes the wrong story, and a form left
    showing the story that is gone."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "northwind.md"
        await pick(pilot, screen, DASHBOARD)
        await pilot.press("D")
        await pilot.pause()
        assert isinstance(pilot.app.screen, Confirm)
        assert f'delete "{DASHBOARD}"?' in shown(pilot.app.screen)
        await pilot.press("n")
        await pilot.pause()
        assert DASHBOARD in file.read_text()
        await pilot.press("D")
        await pilot.pause()
        await pilot.press("y")
        await pilot.pause()
        remaining = [story.title for story in read_story_file(file).stories]
        assert remaining == [
            "GraphQL federation across four services",
            "Event-driven order pipeline",
        ]
        assert not any(DASHBOARD in t for t in titles(screen))
        assert not screen.query_one(EvidenceTab).query(Input)
        assert saved_messages == [True]

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_refused_delete_is_still_said_after_the_form_follows_the_file(tmp_path: Path) -> None:
    """Catches a refusal wiped by the redraw that follows the outside edit: the story is
    still there and the owner is told nothing."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "northwind.md"
        await pick(pilot, screen, DASHBOARD)
        await pilot.press("D")
        await pilot.pause()
        file.write_text(file.read_text() + "\nedited elsewhere\n")
        edited = file.read_bytes()
        await pilot.press("y")
        await pilot.pause()
        await back_from_editor(pilot)
        status = str(screen.query_one("#ev-status", Static).render())
        assert "changed since it was opened" in status
        assert file.read_bytes() == edited

    on_profile(tmp_path, scenario, tab="evidence")


def test_deleting_the_last_story_says_the_file_goes_too(tmp_path: Path) -> None:
    """Catches a delete that removes a file without saying so, and one that leaves an empty
    file the parser then refuses."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "lazy-apply.md"
        text = file.read_text()
        file.write_text(text[: text.index("## Offline-testable")].rstrip() + "\n")
        await pilot.press("ctrl+r")
        await pilot.pause()
        await pick(pilot, screen, "Grounded RAG fit engine")
        await pilot.press("D")
        await pilot.pause()
        assert 'delete "Grounded RAG fit engine" and its file, the last story in it?' in shown(
            pilot.app.screen
        )
        await pilot.press("y")
        await pilot.pause()
        assert not file.exists()

    on_profile(tmp_path, scenario, tab="evidence")


def test_esc_with_typed_evidence_asks_before_leaving(tmp_path: Path) -> None:
    """Catches an esc that drops a half-written story: only the facts tab's typing was
    guarded."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        tab = await pick(pilot, screen, DASHBOARD)
        tab.query_one("#e-tags", Input).focus()
        await pilot.press("x")
        await pilot.press("escape", "escape")
        await pilot.pause()
        assert isinstance(pilot.app.screen, Confirm)
        assert "leave without saving?" in shown(pilot.app.screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_picking_another_story_over_typing_asks_and_no_keeps_the_typing(tmp_path: Path) -> None:
    """Catches a pick that redraws the form over the owner's typing, and a `no` that keeps
    the question open but still switches stories."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        tab = await pick(pilot, screen, DASHBOARD)
        await _type(pilot, screen, "e-tags", "typed")
        rows = screen.query_one(EvidenceList)
        rows.highlighted = next(i for i, t in enumerate(titles(screen)) if "GraphQL" in t)
        rows.action_select()
        await pilot.pause()
        assert isinstance(pilot.app.screen, Confirm)
        assert f'drop your changes to "{DASHBOARD}"?' in shown(pilot.app.screen)
        await pilot.press("n")
        await pilot.pause()
        assert tab.query_one("#e-tags", Input).value == "typed"
        assert "Real-time" in str(rows.get_option_at_index(rows.highlighted or 0).prompt)
        rows.highlighted = next(i for i, t in enumerate(titles(screen)) if "GraphQL" in t)
        rows.action_select()
        await pilot.pause()
        await pilot.press("y")
        await pilot.pause()
        assert tab.query_one("#e-title", Input).value.startswith("GraphQL")

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_facts_save_also_tells_the_app(tmp_path: Path, saved_messages: list[bool]) -> None:
    """Catches a ProfileSaved posted only by the evidence tab: Task 7's reload would miss
    every hard-fact change."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        field(screen, "f-headline").value = "Staff Engineer"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert saved_messages == [True]

    on_profile(tmp_path, scenario)


def test_an_unrelated_return_does_not_lose_a_new_story(tmp_path: Path) -> None:
    """Catches a screen-resume reread that treats the new, unsaved story as a row to refresh
    and redraws the form empty."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        await pilot.press("a")
        await pilot.pause()
        await _choose(pilot, "High-impact work")
        await _choose(pilot, "Northwind Trading")
        await _type(pilot, screen, "e-field-0", "Draft title")
        await away_and_back(pilot)
        await back_from_editor(pilot)
        assert screen.query_one("#e-field-0", Input).value == "Draft title"

    on_profile(tmp_path, scenario, tab="evidence")


def test_ctrl_s_with_no_story_open_says_so(tmp_path: Path) -> None:
    """Catches a save key that does nothing and says nothing when no story is in the form:
    the owner would think the press was lost."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert "pick a story on the left, or press a to add one" in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def _project_file(path: Path, name: str) -> Path:
    """A project file under ``name``, made from the example one."""
    folder = path.parent / "evidence"
    made = folder / name
    made.write_text((folder / "lazy-apply.md").read_text())

    return made


async def _new_job_story(pilot: Pilot[None], screen: EvidenceScreen, company: str) -> None:
    await pilot.press("a")
    await pilot.pause()
    await _choose(pilot, "High-impact work")
    await _choose(pilot, company)
    await _type(pilot, screen, "e-field-0", "Data migration")
    await _type(pilot, screen, "e-field-2", "moved ten years of records")
    await pilot.press("ctrl+s")
    await pilot.pause()


def test_a_file_level_refusal_is_the_status_line_only(tmp_path: Path) -> None:
    """Catches a refusal about the file (an id-prefix clash) that paints the paragraph box red:
    the owner would hunt for a mistake in text that is fine."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        (path.parent / "evidence" / "orchid.md").unlink()
        _project_file(path, "orchid_labs.md")
        await _new_job_story(pilot, screen, "Orchid Labs")
        assert "id prefix" in shown(screen)
        assert not list(screen.query(f".{BAD}"))
        assert not (path.parent / "evidence" / "orchid-labs.md").exists()

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_job_story_is_never_appended_to_a_file_that_belongs_to_something_else(
    tmp_path: Path,
) -> None:
    """Catches an append to `orchid-labs.md` because the file exists, when it is a project: the
    job's story would land in the project, and the file would stop parsing as either."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        (path.parent / "evidence" / "orchid.md").unlink()
        other = _project_file(path, "orchid-labs.md")
        before = other.read_bytes()
        await _new_job_story(pilot, screen, "Orchid Labs")
        assert other.read_bytes() == before
        assert "orchid-labs.md already exists" in shown(screen)
        assert not list(screen.query(f".{BAD}"))

    on_profile(tmp_path, scenario, tab="evidence")


def test_the_form_says_where_the_story_belongs_and_opens_at_its_top(tmp_path: Path) -> None:
    """Catches a form with no context (which job is this story going under?) and a new story
    that opens scrolled past its Title label and the 'not saved yet' note."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        await pilot.press("a")
        await pilot.pause()
        await _choose(pilot, "High-impact work")
        await _choose(pilot, "Northwind Trading")
        tab = screen.query_one(EvidenceTab)
        assert "template: High-impact work \N{MIDDLE DOT} job: Northwind Trading" in shown(screen)
        assert tab.scroll_y == 0
        await pick(pilot, screen, "Grounded RAG fit engine")
        assert "project: Lazy Apply" in shown(screen)
        assert "template:" not in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_two_positions_at_one_company_are_told_apart_in_the_picker(tmp_path: Path) -> None:
    """Catches identical rows for two roles at the same company: the owner cannot tell which
    one a story would be filed under."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        await pilot.press("a")
        await pilot.pause()
        await _choose(pilot, "High-impact work")
        options = pilot.app.screen.query_one("#pick-list", OptionList)
        prompts = [str(options.get_option_at_index(i).prompt) for i in range(options.option_count)]
        assert "Northwind Trading \N{EM DASH} Senior Full-Stack Engineer" in prompts

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_new_story_whose_file_appeared_meanwhile_says_how_to_go_on(tmp_path: Path) -> None:
    """Catches a bare `already exists` on every later ctrl+s, after the pending pick's file was
    made in the editor: the owner is left with a form that can never save and no way out."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        folder = path.parent / "evidence"
        (folder / "orchid.md").unlink()
        await pilot.press("ctrl+r")
        await pilot.pause()
        await pilot.press("a")
        await pilot.pause()
        await _choose(pilot, "High-impact work")
        await _choose(pilot, "Orchid Labs")
        await _type(pilot, screen, "e-field-0", "Data migration")
        await _type(pilot, screen, "e-field-2", "moved ten years of records")
        _project_file(path, "orchid-labs.md")
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert (
            "orchid-labs.md already exists; copy your text, then add the story to it again"
        ) in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_tag_with_a_bracket_marks_the_tags_box(tmp_path: Path) -> None:
    """Catches a refusal that blames the paragraph (or no box): the owner typed the ``]`` in
    the tags box and would look for it in prose that is fine."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        await pick(pilot, screen, DASHBOARD)
        await _type(pilot, screen, "e-tags", "react, a]b")
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert screen.query_one("#e-tags").has_class(BAD)
        assert not screen.query_one("#e-paragraph").has_class(BAD)
        assert "']'" in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_tool_with_a_bracket_marks_the_tools_box_in_a_template(tmp_path: Path) -> None:
    """Catches a tags box that is looked up by the single-box id only: a templated story has
    no such box, and the refusal would mark nothing."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        add_templated(path)
        await pilot.press("ctrl+r")
        await pilot.pause()
        tab = await pick(pilot, screen, TITLE)
        template = tab._template
        assert template is not None
        index = next(i for i, each in enumerate(template.fields) if each.use == "tags")
        await _type(pilot, screen, f"e-field-{index}", "a]b")
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert screen.query_one(f"#e-field-{index}").has_class(BAD)

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_hand_story_with_a_list_keeps_it_and_is_clean(tmp_path: Path) -> None:
    """Catches an unwrap that folds ``- a`` / ``- b`` into one line in the box, and a dirty
    flag that then reads the folding as typing."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = path.parent / "evidence" / "northwind.md"
        text = file.read_text()
        marker = "Rebuilt the firm's trading dashboard"
        file.write_text(text.replace(marker, f"Did:\n- first\n- second\n\n{marker}", 1))
        await pilot.press("ctrl+r")
        await pilot.pause()
        tab = await pick(pilot, screen, DASHBOARD)
        assert tab.query_one("#e-paragraph", TextArea).text.startswith("Did:\n- first\n- second")
        assert not tab.dirty()

    on_profile(tmp_path, scenario, tab="evidence")


def _row(screen: EvidenceScreen, title: str) -> str:
    return next(text for text in titles(screen) if title in text)


def test_saving_a_polished_story_keeps_the_polished_paragraph(tmp_path: Path) -> None:
    """Catches the form rebuilding the paragraph from the answers on every save: fixing one
    typo in the title would silently replace the polished prose."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = add_polished(path)
        await pilot.press("ctrl+r")
        await pilot.pause()
        await pick(pilot, screen, TITLE)
        await _type(pilot, screen, "e-field-0", "Button clean-up")
        await pilot.press("ctrl+s")
        await pilot.pause()
        story = read_story_file(file).stories[-1]
        assert story.title == "Button clean-up"
        assert (story.paragraph, story.tags) == (DRAFT, DRAFT_TAGS)
        assert polish_state(story) == "polished"
        assert "\N{SPARKLES}" in _row(screen, "Button clean-up")
        assert "changed since polish" not in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_stale_polish_with_an_unknown_template_offers_no_keys(tmp_path: Path) -> None:
    """Catches a note that offers ``u`` where there is no template to rebuild the words from."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = add_polished(path)
        text = file.read_text().replace("template: high-impact-work", "template: retired")
        file.write_text(text.replace("result: 30 variants", "result: 40 variants"))
        await pilot.press("ctrl+r")
        await pilot.pause()
        await pick(pilot, screen, TITLE)
        assert "template 'retired' not found" in shown(screen)
        assert "changed since polish" not in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_changed_answer_marks_the_story_changed_and_keeps_the_prose(tmp_path: Path) -> None:
    """Catches a mark computed from the paragraph alone, which would go on saying the story
    is polished over answers the prose no longer tells."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = add_polished(path)
        await pilot.press("ctrl+r")
        await pilot.pause()
        tab = await pick(pilot, screen, TITLE)
        template = tab._template
        assert template is not None
        index = next(i for i, each in enumerate(template.fields) if each.key == "result")
        await _type(pilot, screen, f"e-field-{index}", "30 variants became 4")
        await pilot.press("ctrl+s")
        await pilot.pause()
        story = read_story_file(file).stories[-1]
        assert (story.paragraph, story.tags) == (DRAFT, DRAFT_TAGS)
        assert story.words is not None
        assert story.words.fields["result"] == "30 variants became 4"
        assert polish_state(story) == "changed"
        assert "\N{LOWER RIGHT PENCIL}" in _row(screen, TITLE)
        assert "changed since polish: p to polish again, u to use your own words" in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")
