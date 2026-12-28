"""Writing and deleting one story, what a refusal is called, and whether a file moved since it
was read. No widgets.

``stories.file`` raises three kinds of thing (the file moved, the parser would not read it
back, the disk said no) and the screen needs one answer to show: a message, and the box it is
about when it is about one. This module is the single place that turns each into that answer, so
the pane's save and its delete cannot word the same refusal two ways.

A new story either starts a file (its front matter came from ``story_targets``) or is appended
to one that exists. The fingerprint an append needs is read here, at save time: a new story has
no earlier reading of its file to compare with, and the append lands after whatever is there.
"""

from __future__ import annotations

from dataclasses import dataclass

from lazyapply_core.profile_file import fingerprint_bytes
from lazyapply_core.stories.file import (
    Story,
    StoryChangedError,
    StoryFile,
    StoryRefusedError,
    delete_story,
    new_story_file,
    save_story,
)
from lazyapply_core.tui.profile.evidence_menu import Entry
from lazyapply_core.tui.profile.template_picker import Pick

STALE_PICK = " already exists; copy your text, then add the story to it again"
"""Said when a new story's file appeared after the place was chosen: the pick is stale, and
choosing the place again finds the file and appends to it. It names no key, because it is read
on the form and on the polish screen, where ``a`` accepts and leaving drops the draft."""


@dataclass(frozen=True)
class Refused:
    """A write that did not happen: what to say, and which box it is about (or ``None``)."""

    message: str
    field: str | None


def moved(story_file: StoryFile) -> bool:
    """True when the file is no longer the one read, or cannot be read."""
    try:
        return fingerprint_bytes(story_file.path.read_bytes()) != story_file.fingerprint
    except OSError:
        return True


def write_story(
    story: Story, *, pick: Pick | None, entry: Entry | None, story_file: StoryFile | None
) -> Refused | None:
    """Write ``story`` as a new story (``pick``) or over the one ``entry`` stands for."""
    try:
        if pick is not None:
            _append(pick, story)
        elif entry is not None and story_file is not None:
            save_story(entry.path, story, replacing=entry.title, expected=story_file.fingerprint)
    except StoryChangedError as exc:
        return Refused(str(exc), None)
    except StoryRefusedError as exc:
        return Refused(str(exc), exc.field)
    except OSError as exc:
        return Refused(f"not saved: {exc}", None)

    return None


def remove_story(entry: Entry, story_file: StoryFile) -> Refused | None:
    """Delete the story ``entry`` stands for; the file goes with its last story."""
    if entry.title is None:
        return Refused("nothing to delete here", None)
    try:
        delete_story(entry.path, entry.title, expected=story_file.fingerprint)
    except StoryChangedError as exc:
        return Refused(str(exc), None)
    except StoryRefusedError as exc:
        return Refused(str(exc), exc.field)
    except OSError as exc:
        return Refused(f"not deleted: {exc}", None)

    return None


def _append(pick: Pick, story: Story) -> None:
    if pick.front is not None:
        try:
            new_story_file(pick.target, pick.front, story)
        except StoryRefusedError as exc:
            if pick.target.exists():
                raise StoryRefusedError(exc.field, f"{pick.target.name}{STALE_PICK}") from exc
            raise
        return
    try:
        expected = fingerprint_bytes(pick.target.read_bytes())
    except FileNotFoundError:
        raise StoryChangedError(pick.target.name) from None
    save_story(pick.target, story, replacing=None, expected=expected)
