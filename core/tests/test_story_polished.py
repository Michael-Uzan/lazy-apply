"""Which words a story's paragraph is: the owner's own, an accepted polish, or a stale one."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from evidence_fixtures import ANSWERS, DRAFT, DRAFT_TAGS, TITLE, add_polished
from lazyapply_core.ingest.words import Words
from lazyapply_core.stories.file import (
    Story,
    hand_edited,
    read_story_file,
    save_story,
    stamped,
)
from lazyapply_core.stories.polished import accept, own_words, polish_state
from lazyapply_core.stories.templates import StoryTemplate, render, template_by_slug
from service_fixtures import EXAMPLE


def _template() -> StoryTemplate:
    template = template_by_slug("high-impact-work")
    assert template is not None

    return template


def _story() -> Story:
    paragraph, tags = render(_template(), ANSWERS)
    words = Words("high-impact-work", dict(ANSWERS), "")

    return stamped(Story(TITLE, tags, paragraph, words))


def _answered(story: Story, **changes: str) -> Story:
    assert story.words is not None
    words = dataclasses.replace(story.words, fields={**story.words.fields, **changes})

    return dataclasses.replace(story, words=words)


def test_a_story_never_polished_is_own_words() -> None:
    """Catches a state that reads an empty `polished` as a stale one."""
    assert polish_state(_story()) == "own"
    assert polish_state(Story("By hand", (), "Prose.", None)) == "own"


def test_an_accepted_draft_is_polished_and_not_a_hand_edit() -> None:
    """Catches an accept that forgets to restamp: the draft would read as edited outside,
    and the form would drop to the single box."""
    story = accept(_story(), DRAFT, DRAFT_TAGS)

    assert (story.paragraph, story.tags) == (DRAFT, DRAFT_TAGS)
    assert polish_state(story) == "polished" and not hand_edited(story)


def test_a_changed_answer_makes_the_polish_stale() -> None:
    """Catches a state computed from the paragraph alone."""
    story = _answered(accept(_story(), DRAFT, DRAFT_TAGS), result="one variant")

    assert polish_state(story) == "changed"


def test_a_polished_paragraph_edited_in_an_editor_is_the_truth() -> None:
    """Catches a state read from the answers alone: the edit would show as polished or be
    reverted."""
    story = dataclasses.replace(accept(_story(), DRAFT, DRAFT_TAGS), paragraph="My own line.")

    assert hand_edited(story) and polish_state(story) == "own"


def test_own_words_brings_back_the_answers_and_forgets_the_polish() -> None:
    """Catches a revert that keeps the old tags or the `polished` line, leaving the story
    marked as changed forever."""
    story = own_words(accept(_story(), DRAFT, DRAFT_TAGS), _template())

    assert (story.paragraph, story.tags) == render(_template(), ANSWERS)
    assert story.words is not None and story.words.polished == ""
    assert polish_state(story) == "own" and not hand_edited(story)


def test_a_story_without_answers_cannot_take_a_polish() -> None:
    """Catches an accept that silently returns the story unchanged: the draft the owner
    accepted would be gone."""
    with pytest.raises(ValueError, match="answers"):
        accept(Story("By hand", (), "Prose.", None), DRAFT, DRAFT_TAGS)


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_a_polished_story_reads_back_and_saves_again_in_either_line_ending(
    tmp_path: Path, eol: str
) -> None:
    """Catches a reader that keeps carriage returns: in a CRLF file the stamp would never
    match, and a kept paragraph of two paragraphs would be refused on the next save."""
    profile = tmp_path / "profile.json"
    (tmp_path / "evidence").mkdir()
    source = (EXAMPLE / "evidence" / "northwind.md").read_bytes()
    file = tmp_path / "evidence" / "northwind.md"
    file.write_bytes(source.replace(b"\n", eol.encode()))
    untouched = file.read_bytes()
    path = add_polished(profile)
    read = read_story_file(path)
    two = accept(read.stories[-1], "First part.\n\nSecond part.", DRAFT_TAGS)
    save_story(path, two, replacing=TITLE, expected=read.fingerprint)
    again = read_story_file(path)
    kept = again.stories[-1]
    save_story(path, kept, replacing=TITLE, expected=again.fingerprint)

    assert polish_state(kept) == "polished"
    assert kept.paragraph == "First part.\n\nSecond part."
    written = file.read_bytes()
    assert written.startswith(untouched)
    assert written.count(b"\n") == written.count(eol.encode())


def test_an_answer_holding_the_escaped_arrow_stays_polished_once_saved(tmp_path: Path) -> None:
    """Catches a hash of the answers as typed: ``-- >`` reads back as ``-->``, so the story
    would turn changed the moment it was saved."""
    (tmp_path / "evidence").mkdir()
    file = tmp_path / "evidence" / "northwind.md"
    file.write_bytes((EXAMPLE / "evidence" / "northwind.md").read_bytes())
    story = accept(_answered(_story(), result="30 -- > 6"), DRAFT, DRAFT_TAGS)
    save_story(file, story, replacing=None, expected=read_story_file(file).fingerprint)

    assert polish_state(read_story_file(file).stories[-1]) == "polished"
