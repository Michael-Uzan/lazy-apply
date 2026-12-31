"""``p`` on a story whose text was edited in its file: what happens to the old answers."""

from __future__ import annotations

from pathlib import Path

from textual.pilot import Pilot
from textual.widgets import Input, TextArea

from evidence_fixtures import ANSWERS, TITLE, add_templated
from lazyapply_core.tui.profile import polish_menu
from lazyapply_core.tui.profile.evidence_menu import NOTE_HAND_EDITED
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from polish_fixtures import back, open_polish, open_story, story_of
from profile_fixtures import on_profile, shown

EDITED = "Rebuilt every button by hand."


def _edit(path: Path) -> Path:
    """The templated story with its paragraph replaced in the file, as an editor would."""
    file = add_templated(path)
    file.write_text(file.read_text().replace(story_of(file, TITLE).paragraph, EDITED))

    return file


def test_esc_and_a_save_keep_the_edit_the_new_answer_and_the_old_answers(tmp_path: Path) -> None:
    """Catches an esc that turns the form into questions holding only the edit: the next
    ctrl+s then wrote over every old answer, though no polish was accepted."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = _edit(path)
        old = story_of(file, TITLE)
        assert old.words is not None and old.words.fields == ANSWERS
        tab = await open_story(pilot, screen, TITLE)
        polish = await open_polish(pilot)
        assert polish_menu.KEPT_EDIT in shown(polish)
        assert polish_menu.KEPT not in shown(polish)
        polish.query_one("#p-answer-0", TextArea).text = "adopted by four teams"
        await back(pilot, "escape")
        assert NOTE_HAND_EDITED in shown(screen) and tab.dirty()
        assert tab.query_one("#e-tags", Input).value == ", ".join(old.tags)
        await pilot.press("ctrl+s")
        await pilot.pause()
        saved = story_of(file, TITLE)
        assert EDITED in saved.paragraph and "adopted by four teams" in saved.paragraph
        assert saved.words is not None and saved.words.fields == ANSWERS

    on_profile(tmp_path, scenario, tab="evidence")


def test_accepting_puts_the_edit_in_place_of_the_old_answers(tmp_path: Path) -> None:
    """Catches the request built as for any other story, from the answers the edit
    replaced: only this path knows from the file that it was edited."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = _edit(path)
        await open_story(pilot, screen, TITLE)
        await open_polish(pilot)
        await back(pilot, "a")
        words = story_of(file, TITLE).words
        assert words is not None and words.fields["what you did"] == EDITED
        assert not words.fields.get("problem")

    on_profile(tmp_path, scenario, tab="evidence")
