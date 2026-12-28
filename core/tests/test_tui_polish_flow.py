"""``p`` and ``u`` on the evidence tab: what is sent to be polished, and what reaches the file."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from textual.pilot import Pilot
from textual.widgets import Input, Static, TextArea

from evidence_fixtures import TITLE, add_templated, pick
from lazyapply_core.polish.fake import FakePolisher
from lazyapply_core.stories.file import read_story_file
from lazyapply_core.stories.polished import polish_state
from lazyapply_core.tui.profile import polish_flow
from lazyapply_core.tui.profile.evidence_menu import POLISHED_MARK
from lazyapply_core.tui.profile.evidence_tab import EvidenceTab
from lazyapply_core.tui.profile.field_flags import BAD
from lazyapply_core.tui.profile.screen import ProfileScreen
from polish_fixtures import (
    BOX,
    DASHBOARD,
    back,
    northwind,
    open_polish,
    open_story,
    row_of,
    story_of,
    until,
)
from profile_fixtures import SAVED, back_from_editor, on_profile, shown

PROSE = "listed every variant and built shared components"


def test_accepting_writes_only_this_story_and_is_not_an_outside_change(tmp_path: Path) -> None:
    """Catches an accept that rewrites the file, keeps the old fingerprint, or lets the
    screen's return call the owner's own write "changed outside"."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        file = add_templated(path)
        tab = await open_story(pilot, screen, TITLE)
        tab.query_one("#e-field-2", TextArea).text = "rebuilt every variant"
        before = file.read_text().split("## " + TITLE)[0]
        await open_polish(pilot)
        await back(pilot, "a")
        await back_from_editor(pilot)
        after = file.read_text()
        assert after.split("## " + TITLE)[0] == before
        assert "rebuilt every variant" in after and "polished:" in after
        assert polish_state(story_of(file, TITLE)) == "polished"
        assert row_of(screen, TITLE).startswith(POLISHED_MARK)
        assert SAVED in shown(screen)
        assert "changed outside" not in shown(screen)
        assert not tab.dirty()
        assert BOX not in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_esc_puts_typed_answers_in_the_form_and_writes_nothing(tmp_path: Path) -> None:
    """Catches an esc that drops the answers, saves them unasked, or lets the screen's
    return redraw the form over them or call the file changed."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        file = add_templated(path)
        tab = await open_story(pilot, screen, TITLE)
        before = file.read_bytes()
        polish = await open_polish(pilot)
        polish.query_one("#p-answer-0", TextArea).text = "adopted by four teams"
        await pilot.press("r")
        await until(pilot, lambda: not polish.busy)
        await back(pilot, "escape")
        await back_from_editor(pilot)
        assert file.read_bytes() == before
        result = tab.query_one("#e-field-5", TextArea).text
        assert result == "30 variants became 6\nadopted by four teams"
        assert tab.dirty()
        assert "changed outside" not in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_esc_with_nothing_answered_leaves_the_single_box_as_it_was(tmp_path: Path) -> None:
    """Catches a form turned into questions, and marked dirty, by opening and leaving."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        before = northwind(path).read_bytes()
        tab = await pick(pilot, screen, DASHBOARD)
        await open_polish(pilot)
        await back(pilot, "escape")
        assert tab.query("#e-paragraph") and not tab.dirty()
        assert northwind(path).read_bytes() == before

    on_profile(tmp_path, scenario, tab="evidence")


def test_answers_on_a_single_box_story_become_a_form_that_saves_them_all(
    tmp_path: Path,
) -> None:
    """Catches answers with nowhere to go on a story with one box, and a save of the new
    form that loses the paragraph or the tags the story already had."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        file = northwind(path)
        old = story_of(file, DASHBOARD)
        before = file.read_bytes()
        tab = await pick(pilot, screen, DASHBOARD)
        polish = await open_polish(pilot)
        polish.query_one("#p-answer-0", TextArea).text = "adopted by four teams"
        await back(pilot, "escape")
        assert tab.dirty() and file.read_bytes() == before
        assert "900ms" in tab.query_one("#e-field-2", TextArea).text
        await pilot.press("ctrl+s")
        await pilot.pause()
        saved = story_of(file, DASHBOARD)
        assert " ".join(old.paragraph.split()) in saved.paragraph
        assert "adopted by four teams" in saved.paragraph
        assert saved.tags == old.tags

    on_profile(tmp_path, scenario, tab="evidence")


def test_accepting_a_hand_written_story_keeps_its_paragraph_as_an_answer(tmp_path: Path) -> None:
    """Catches an accept that writes a block with no trace of the words it replaced."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        file = northwind(path)
        old = " ".join(story_of(file, DASHBOARD).paragraph.split())
        await pick(pilot, screen, DASHBOARD)
        await open_polish(pilot)
        await back(pilot, "a")
        words = story_of(file, DASHBOARD).words
        assert words is not None and words.fields["what you did"] == old
        assert polish_state(story_of(file, DASHBOARD)) == "polished"

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_new_story_needs_a_title_and_accept_writes_it_in_its_place(tmp_path: Path) -> None:
    """Catches a polish of an untitled story, and an accept that only knows how to
    replace a story already in a file."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        file = northwind(path)
        count = len(read_story_file(file).stories)
        await pilot.press("a")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        tab = screen.query_one(EvidenceTab)
        tab.query_one("#e-field-2", TextArea).text = PROSE
        screen.set_focus(None)
        await pilot.press("p")
        await pilot.pause()
        assert pilot.app.screen is screen
        assert "Title: give the story a few words" in shown(screen)
        assert tab.query_one("#e-field-0", Input).has_class(BAD)
        tab.query_one("#e-field-0", Input).value = "Component library"
        await open_polish(pilot)
        await back(pilot, "a")
        assert len(read_story_file(file).stories) == count + 1
        assert polish_state(story_of(file, "Component library")) == "polished"
        assert tab.pending is None

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_file_edited_during_a_polish_refuses_the_accept(tmp_path: Path) -> None:
    """Catches an accept that rereads the file just before writing, over an edit the
    owner made meanwhile, and a refusal that closes the screen and loses the draft."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        file = add_templated(path)
        await open_story(pilot, screen, TITLE)
        polish = await open_polish(pilot)
        draft = polish.query_one("#p-draft", TextArea).text
        file.write_text(file.read_text() + "\nedited elsewhere\n")
        edited = file.read_bytes()
        await back_from_editor(pilot)
        await pilot.press("a")
        await pilot.pause()
        assert pilot.app.screen is polish
        assert "changed since" in str(polish.query_one("#p-status", Static).render())
        assert polish.query_one("#p-draft", TextArea).text == draft
        assert file.read_bytes() == edited

    on_profile(tmp_path, scenario, tab="evidence")


def test_leaving_after_an_outside_edit_cannot_save_over_it(tmp_path: Path) -> None:
    """Catches a form redrawn from the edited file while the polish screen is up: the old
    answers then land on the new story, and ctrl+s writes them over the owner's edit."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        file = add_templated(path)
        tab = await open_story(pilot, screen, TITLE)
        polish = await open_polish(pilot)
        file.write_text(file.read_text().replace("I led it", "we led it"))
        edited = file.read_bytes()
        await back_from_editor(pilot)
        polish.query_one("#p-answer-0", TextArea).text = "adopted by four teams"
        await back(pilot, "escape")
        assert "adopted by four teams" in tab.query_one("#e-field-5", TextArea).text
        assert "changed outside" in shown(screen)
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert file.read_bytes() == edited

    on_profile(tmp_path, scenario, tab="evidence")


def test_a_write_that_raises_is_said_on_the_polish_screen(tmp_path: Path) -> None:
    """Catches an accept that lets an error through: the app would close on it."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        add_templated(path)
        await open_story(pilot, screen, TITLE)
        polish = await open_polish(pilot)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(polish_flow, "write_story", _boom)
            await pilot.press("a")
            await pilot.pause()
        assert pilot.app.screen is polish
        assert "ValueError: boom" in str(polish.query_one("#p-status", Static).render())

    on_profile(tmp_path, scenario, tab="evidence")


def _boom(*args: object, **kwargs: object) -> None:
    raise ValueError("boom")


def test_p_and_u_type_in_a_box_and_do_nothing_on_the_facts_tab(tmp_path: Path) -> None:
    """Catches bindings that steal the letters from a title being typed, or act on a
    story that is not showing."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        tab = await pick(pilot, screen, DASHBOARD)
        box = tab.query_one("#e-title", Input)
        box.value = ""
        box.focus()
        await pilot.press("p", "u")
        assert box.value == "pu" and pilot.app.screen is screen
        screen.set_focus(None)
        await pilot.press("1", "p", "u")
        await pilot.pause()
        assert pilot.app.screen is screen

    on_profile(tmp_path, scenario, tab="evidence")


def test_p_uses_the_session_in_force_when_it_is_pressed(tmp_path: Path) -> None:
    """Catches a polisher kept from when the screen opened: a changed setting would not
    apply until a restart."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        session = screen._session
        later = FakePolisher()
        screen.use(
            dataclasses.replace(session, deps=dataclasses.replace(session.deps, polisher=later))
        )
        await pick(pilot, screen, DASHBOARD)
        await open_polish(pilot)
        assert len(later.briefs) == 1

    on_profile(tmp_path, scenario, tab="evidence")
