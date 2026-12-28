"""What the evidence form says, decided from a story and its file, with no widgets.

Split from ``evidence_tab`` so the tab holds only what draws and reads boxes: which note sits
above a form, what a story with no form says, where a story belongs, how a hard-wrapped paragraph
is unwrapped and what is wrong with a title are all functions of plain values, read apart from
Textual.
"""

from __future__ import annotations

import re

from lazyapply_core.stories.file import Story, StoryFile, hand_edited
from lazyapply_core.stories.polished import polish_state
from lazyapply_core.stories.templates import StoryTemplate, template_by_slug
from lazyapply_core.tui.profile.evidence_menu import (
    BROKEN_FILE_FIX,
    NOTE_CHANGED,
    NOTE_HAND_EDITED,
    Entry,
)
from lazyapply_core.tui.profile.facts_menu import FieldError

PICK_ONE = "Pick a story on the left."
"""What the form says before anything is picked."""


_BLOCK_LINE = re.compile(r"^(?: {0,3}(?:[-*+]|\d+[.)])[ \t]| {4,}|\t|[ \t]*(?:```|~~~))")
"""A line that is its own line: a list item, an indented block or a code fence."""


def unwrap(paragraph: str) -> str:
    """``paragraph`` with the line breaks inside each paragraph turned into spaces.

    A hand-written story is hard-wrapped at the editor's width; in a box of another width that
    is a ragged column. Blank lines between paragraphs stay, and so does a line break before a
    list item, an indented block or a code fence, and inside a fence: joining those would turn
    ``- a`` and ``- b`` into one sentence."""
    out: list[str] = []
    gap = ""
    fenced = False
    for raw in paragraph.strip().splitlines():
        line = raw.rstrip()
        fence = line.lstrip().startswith(("```", "~~~"))
        if fenced:
            out.append(f"\n{line}")
            fenced = not fence
            gap = "\n" if fence else ""
            continue
        if not line:
            gap = "\n\n"
            continue
        own_line = _BLOCK_LINE.match(line) is not None
        text = line if own_line else " ".join(line.split())
        separator = gap or ("\n" if own_line else " ")
        out.append(text if not out else separator + text)
        gap = ""
        fenced = fence

    return "".join(out)


def find(entry: Entry | None, story_file: StoryFile | None) -> Story | None:
    if entry is None or story_file is None or entry.title is None:
        return None
    for story in story_file.stories:
        if story.title == entry.title:
            return story

    return None


def template_of(story: Story | None) -> StoryTemplate | None:
    """The template to draw ``story`` by, or ``None`` for the single box."""
    if story is None or story.words is None or hand_edited(story):
        return None

    return template_by_slug(story.words.template)


def template_for(story: Story, group: str) -> StoryTemplate:
    """The template a polish of ``story`` goes by: its own when this release has it, else the
    one for a job or for a project."""
    named = template_by_slug(story.words.template) if story.words is not None else None
    if named is not None:
        return named
    fallback = template_by_slug("high-impact-work" if group == "job" else "side-project")
    assert fallback is not None, "a built-in template is missing"

    return fallback


def notes(
    entry: Entry | None, story: Story | None, template: StoryTemplate | None
) -> tuple[str, ...]:
    notes: list[str] = []
    if entry is not None and entry.problem and story is not None:
        notes.append(entry.problem)
    if story is not None and story.words is not None and template is None:
        if hand_edited(story):
            notes.append(NOTE_HAND_EDITED)
        else:
            notes.append(f"template '{story.words.template}' not found; showing the paragraph")
    if story is not None and template is not None and polish_state(story) == "changed":
        notes.append(NOTE_CHANGED)

    return tuple(notes)


def where_line(entry: Entry | None, story: Story | None, template: StoryTemplate | None) -> str:
    """Where the story belongs: its template (when the form has one) and its job or project."""
    if entry is None or story is None:
        return ""
    where = f"{entry.group}: {entry.heading}"
    if template is None or story.words is None:
        return where

    return f"template: {template.name} \N{MIDDLE DOT} {where}"


def message(entry: Entry | None, story: Story | None) -> str:
    if entry is None:
        return PICK_ONE
    if story is not None:
        return ""
    problem = entry.problem or f"'{entry.title}' is no longer in {entry.path.name}"
    if entry.title is None and entry.path.exists():
        return f"{problem}\n\n{BROKEN_FILE_FIX}"

    return problem


def title_error(title: str) -> FieldError | None:
    if "\n" in title:
        return FieldError("title", "Title: one line only")
    if not title.strip():
        return FieldError("title", "Title: give the story a few words")

    return None
