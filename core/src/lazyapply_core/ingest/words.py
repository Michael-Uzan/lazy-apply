"""The ``your words`` block: a story's raw answers, kept beside the paragraph built from them.

A story written from the TUI is a paragraph plus the template answers it came from. The
answers live in the same ``.md`` inside an HTML comment, so one file is the whole story and
a hand edit sees both. Search must never read them: the parser removes the block (``find``)
before it takes tags, prose and the embedded text, so notes the owner wrote for themselves
are never retrieved or cited.

The reader is lenient on purpose. A hand edit that loses two spaces, drops ``written:`` or
adds a key a newer template knows must not cost the owner another field, so an unplaced line
joins the field above and decoding never raises. The writer is strict: a ``-->`` inside an
answer is written ``-- >`` so it cannot close the comment, and read back as ``-->``. An answer
that already holds a literal ``-- >`` therefore reads back as ``-->``; that loss is accepted.

Two hashes are kept, because they answer two questions. ``written`` is of the paragraph and
tags, and tells whether they were edited by hand. ``polished`` is of the answers as they were
when a polished draft was accepted over the paragraph, and tells whether the draft still
tells what the answers say. It is written only when set, so a story nobody polished keeps the
block it had.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from lazyapply_core.hashing import content_hash

_OPEN = "<!-- your words"
_CLOSE = "-->"
_ESCAPED_CLOSE = "-- >"
_OPENER = re.compile(rf"{re.escape(_OPEN)}\b")
_BLOCK = re.compile(rf"{re.escape(_OPEN)}\b(?P<body>.*?){re.escape(_CLOSE)}\n?", re.DOTALL)
_KEY = r"[a-z][a-z &/-]*"
_KEY_PATTERN = re.compile(_KEY)
_KEY_LINE = re.compile(rf"^(?P<key>{_KEY}):[ \t]?(?P<value>.*)$")
_INDENT = "  "
_TEMPLATE = "template"
_WRITTEN = "written"
_POLISHED = "polished"
_RESERVED = (_TEMPLATE, _WRITTEN, _POLISHED)


@dataclass(frozen=True)
class Words:
    """The template used, each field's answer in the order written, and the two hashes."""

    template: str
    fields: dict[str, str]
    written: str
    polished: str = ""
    """``answers_hash`` of the fields when a draft was accepted; empty when none was."""


def find(raw: str) -> tuple[Words | None, str]:
    """Return the first block in ``raw`` and ``raw`` with it removed, or ``(None, raw)``."""
    match = _BLOCK.search(raw)
    if match is None:
        return None, raw

    rest = raw[: match.start()] + raw[match.end() :]
    return _decode(match.group("body")), rest


def strip(raw: str) -> str:
    """``raw`` with every block removed, so none of the owner's notes can be embedded.

    Raises:
        ValueError: if an opener has no closing ``-->``. Decoding is lenient, ingest is not:
            an unclosed block would otherwise be searched and cited.
    """
    rest = _BLOCK.sub("", raw)
    if _OPENER.search(rest) is not None:
        raise ValueError("has a 'your words' block with no closing -->")
    return rest


def encode(words: Words) -> str:
    """The whole comment: template first, each field in order, then ``written`` and, when
    set, ``polished``."""
    lines = [_OPEN, *_entry(_TEMPLATE, words.template)]
    for key, value in words.fields.items():
        if key in _RESERVED:
            raise ValueError(f"{key!r} is reserved and cannot be a field")
        lines.extend(_entry(key, value))
    lines.extend(_entry(_WRITTEN, words.written))
    if words.polished:
        lines.extend(_entry(_POLISHED, words.polished))
    lines.append(_CLOSE)
    return "\n".join(lines)


def written_hash(paragraph: str, tags: tuple[str, ...]) -> str:
    """Hash of what search embeds from the story, to tell whether the paragraph changed by hand."""
    return content_hash(f"{paragraph}\n{', '.join(tags)}")


def answers_hash(fields: Mapping[str, str]) -> str:
    """Hash of what the answers say: the same for any field order, blank answers left out, and
    the same before and after a save (a typed ``-- >`` reads back as ``-->``)."""
    filled = [f"{key}: {value}" for key, value in sorted(fields.items()) if value.strip()]
    as_read = "\n".join(filled).replace(_ESCAPED_CLOSE, _CLOSE)

    return content_hash(as_read)


def _entry(key: str, value: str) -> list[str]:
    if _KEY_PATTERN.fullmatch(key) is None:
        raise ValueError(f"not a key the reader can find again: {key!r}")
    escaped = value.replace(_CLOSE, _ESCAPED_CLOSE)
    first, *more = escaped.split("\n")
    head = f"{key}: {first}" if first else f"{key}:"
    return [head, *(_INDENT + line if line else "" for line in more)]


def _decode(body: str) -> Words:
    entries: dict[str, str] = {}
    current: str | None = None
    for line in body.strip("\n").split("\n"):
        key_line = _KEY_LINE.match(line)
        if key_line is not None:
            current = key_line.group("key")
            entries[current] = key_line.group("value")
        elif current is not None:
            entries[current] += "\n" + _unindent(line)

    template = entries.pop(_TEMPLATE, "")
    written = entries.pop(_WRITTEN, "")
    polished = entries.pop(_POLISHED, "").strip()
    fields = {key: value.replace(_ESCAPED_CLOSE, _CLOSE) for key, value in entries.items()}
    return Words(template, fields, written, polished)


def _unindent(line: str) -> str:
    stripped = 0
    while stripped < len(_INDENT) and line[stripped : stripped + 1] == " ":
        stripped += 1
    return line[stripped:]
