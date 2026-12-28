"""Reading and writing one story of an evidence ``.md`` file, and nothing else in it.

The ``.md`` files are the only copy of the owner's evidence, and they edit them in their own
editor too. So a save does three things profile.json's does (``profile_file``): it refuses when
the file changed since it was read (a fingerprint of the bytes), it replaces the file in one
step, and it keeps the file's mode. A fourth is specific to stories: it cuts the new text in at
the story's own span, from its ``##`` to the next, so every other byte stays as it was. The
first design re-serialised the whole file from parsed stories; that rewrites an editor's
spacing, comments and line endings in stories nobody touched, and was dropped.

Nothing is written that the parser would not read back. The whole new text goes through
``parse_evidence`` first, and the story just written must come back with the title, tags and
paragraph it was given: prose holding a ``## `` line parses fine but as a second story, which
is a file that is valid and wrong. A refusal names the field the screen should mark. The
screen cannot be trusted to have checked, so this is the last gate.

A neighbour in the folder is never parsed: a hand-broken file there must not stop a save here.
Only a new file can clash with one (``a_b.md`` and ``a-b.md`` slug alike), and that is checked
by name.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from lazyapply_core.atomic import write_text_atomic
from lazyapply_core.ingest import blocks, front_matter, words
from lazyapply_core.ingest.errors import ParseError
from lazyapply_core.ingest.parser import parse_evidence
from lazyapply_core.ingest.slug import slugify
from lazyapply_core.ingest.words import Words, written_hash
from lazyapply_core.profile_file import fingerprint_bytes

NEW_FILE_MODE = 0o600
"""A new evidence file is career data: readable by its owner only."""


class StoryChangedError(Exception):
    """The file on disk is not the one the caller read, or is gone."""

    def __init__(self, name: str) -> None:
        super().__init__(f"{name} changed since it was opened; reload to see it")


class StoryRefusedError(Exception):
    """A save the parser would reject, with the field to mark and what is wrong."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class Story:
    """One ``##`` block: heading, tags, the paragraph and the answers it was built from."""

    title: str
    tags: tuple[str, ...]
    paragraph: str
    words: Words | None


@dataclass(frozen=True)
class StoryFile:
    """A parsed evidence file: its front matter, its stories and the bytes' fingerprint."""

    path: Path
    front: dict[str, Any]
    stories: tuple[Story, ...]
    fingerprint: str


def hand_edited(story: Story) -> bool:
    """True when the paragraph or tags no longer match what lazyapply last wrote."""
    if story.words is None:
        return False

    return story.words.written != written_hash(story.paragraph, story.tags)


def stamped(story: Story) -> Story:
    """``story`` with its stamp set to what its paragraph and tags hash to now."""
    if story.words is None:
        return story

    words_now = dataclasses.replace(story.words, written=written_hash(story.paragraph, story.tags))
    return dataclasses.replace(story, words=words_now)


def read_story_file(path: Path) -> StoryFile:
    """Parse ``path``; raises ``ParseError`` exactly as ingest would."""
    data = path.read_bytes()
    text = data.decode("utf-8")
    parse_evidence(text, source_file=path.name)
    meta, body, body_line = front_matter.split(text, path.name)
    parts = blocks.split(body, path.name, body_line)
    stories = tuple(_story(part) for part in parts)
    return StoryFile(path, meta, stories, fingerprint_bytes(data))


def save_story(path: Path, story: Story, *, replacing: str | None, expected: str) -> str:
    """Replace the story titled ``replacing`` (append when None); return the new fingerprint.

    Raises:
        StoryChangedError: the file is not the one read. Nothing is written.
        StoryRefusedError: the parser would reject, or misread, the result. Nothing is written.
    """
    text, body_at, parts = _open(path, expected)
    block_text = _in_ending(_story_text(story), text)
    if replacing is None:
        new_text = text + _separator(text) + block_text
        index = len(parts)
    else:
        index = _index_of(parts, replacing, path)
        part = parts[index]
        tail = _eol(text) if index + 1 < len(parts) else ""
        new_text = text[: body_at + part.start] + block_text + tail + text[body_at + part.end :]
    _check(path, new_text, story, index, count=len(parts) + (replacing is None))

    return _write(path, new_text)


def delete_story(path: Path, title: str, *, expected: str) -> str | None:
    """Remove the story titled ``title``; ``None`` when that was the last and the file is gone."""
    text, body_at, parts = _open(path, expected)
    index = _index_of(parts, title, path)
    if len(parts) == 1:
        path.unlink()
        return None

    part = parts[index]
    new_text = text[: body_at + part.start] + text[body_at + part.end :]
    if index + 1 == len(parts):
        new_text = new_text.rstrip() + _eol(text)
    _check(path, new_text, None, index, count=len(parts) - 1)

    return _write(path, new_text)


def new_story_file(path: Path, front: dict[str, Any], story: Story) -> str:
    """Create ``path`` holding ``front`` and one story; refuses an existing or clashing file."""
    if path.exists():
        raise StoryRefusedError("file", f"{path.name} already exists")

    try:
        slug = slugify(path.stem)
    except ValueError as exc:
        raise StoryRefusedError("file", str(exc)) from exc
    for other in path.parent.glob("*.md") if path.parent.is_dir() else ():
        if other.name != path.name and _safe_slug(other.stem) == slug:
            raise StoryRefusedError("file", f"{other.name} already has the id prefix {slug!r}")

    head = yaml.safe_dump(front, sort_keys=False, allow_unicode=True, width=10_000)
    new_text = f"---\n{head}---\n\n{_story_text(story)}"
    _check(path, new_text, story, 0, count=1)
    write_text_atomic(path, new_text)
    path.chmod(NEW_FILE_MODE)

    return fingerprint_bytes(new_text.encode("utf-8"))


def _eol(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _in_ending(block_text: str, text: str) -> str:
    """``block_text`` in the line ending ``text`` uses, so a CRLF file stays CRLF throughout."""
    return block_text.replace("\r\n", "\n").replace("\n", _eol(text))


def _separator(text: str) -> str:
    """What the file lacks to end in one blank line, in its own line ending."""
    eol = _eol(text)
    if text.endswith(eol * 2):
        return ""
    if text.endswith(eol):
        return eol

    return eol * 2


def _safe_slug(stem: str) -> str | None:
    try:
        return slugify(stem)
    except ValueError:
        return None


def _story(part: blocks.Block) -> Story:
    """A story as read, with plain line feeds: the writer puts the file's own ending back."""
    text = part.raw.replace("\r\n", "\n")
    found, _ = words.find(text)
    raw = words.strip(text)
    return Story(part.title, blocks.extract_tags(raw), blocks.prose(raw), found)


def _story_text(story: Story) -> str:
    lines = [f"## {story.title}"]
    if story.tags:
        lines.append(f"tags: [{', '.join(story.tags)}]")
    text = "\n".join(lines) + f"\n\n{story.paragraph}\n"
    if story.words is not None:
        text += f"\n{words.encode(story.words)}\n"

    return text


def _open(path: Path, expected: str) -> tuple[str, int, list[blocks.Block]]:
    """The file's text, where its body starts, and its blocks; the fingerprint must match."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise StoryChangedError(path.name) from None
    if fingerprint_bytes(data) != expected:
        raise StoryChangedError(path.name)

    text = data.decode("utf-8")
    try:
        _, body, body_line = front_matter.split(text, path.name)
        parts = blocks.split(body, path.name, body_line)
    except ParseError as exc:
        raise _refused(exc, path.name) from exc

    return text, len(text) - len(body), parts


def _index_of(parts: list[blocks.Block], title: str, path: Path) -> int:
    for index, part in enumerate(parts):
        if part.title == title:
            return index
    raise StoryRefusedError("file", f"{path.name} has no story titled {title!r}")


def _check(path: Path, new_text: str, story: Story | None, index: int, *, count: int) -> None:
    """Refuse text the parser rejects, or reads as something other than ``story``."""
    bracketed = [tag for tag in story.tags if "]" in tag] if story is not None else []
    if bracketed:
        raise StoryRefusedError(
            "tags", f"Tags: {bracketed[0]!r} has a ']', which a tag cannot hold"
        )
    try:
        parsed = parse_evidence(new_text, source_file=path.name)
    except ParseError as exc:
        raise _refused(exc, path.name) from exc

    if len(parsed) != count:
        raise StoryRefusedError("paragraph", "the text would be read as more than one story")
    if story is None:
        return

    got = parsed[index]
    if got.title != story.title:
        raise StoryRefusedError("title", f"{story.title!r} cannot be written as a heading")
    if got.tags != story.tags or got.body.replace("\r\n", "\n") != story.paragraph.strip():
        raise StoryRefusedError("paragraph", "the text would not read back as written")


def _refused(error: ParseError, name: str) -> StoryRefusedError:
    message = re.sub(rf"^{re.escape(name)}(?: line \d+)?: ", "", str(error))
    if "duplicate block title" in message or "no usable characters" in message:
        return StoryRefusedError("title", message)
    if "empty body" in message or "no closing" in message:
        return StoryRefusedError("paragraph", message)
    return StoryRefusedError("file", message)


def _write(path: Path, text: str) -> str:
    mode = path.stat().st_mode & 0o777
    write_text_atomic(path, text)
    path.chmod(mode)  # the replace gave the new file the default umask, not the old file's bits

    return fingerprint_bytes(text.encode("utf-8"))
