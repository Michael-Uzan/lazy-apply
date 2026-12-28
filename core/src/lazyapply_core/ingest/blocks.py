"""Cutting an evidence body into its ``##`` blocks, and the text each one embeds.

A block is one self-contained claim and is never split mid-story: retrieval returns whole
blocks, and a half of a story cited on its own reads as a claim the owner never made. Each
block remembers the line of its ``##`` heading, so an error can point at the heading the
owner has to open and not at a position counted from somewhere else.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from lazyapply_core.ingest.errors import ParseError

_HEADING = re.compile(r"^##[ \t]+(?P<title>.+?)[ \t\r]*$", re.MULTILINE)
_TAGS_LINE = re.compile(r"^tags:[ \t]*\[(?P<tags>.*?)\][ \t\r]*$", re.MULTILINE)


@dataclass(frozen=True)
class Block:
    """One ``##`` block: its title, the raw text under it, and the 1-based line of its heading.

    ``start`` and ``end`` are offsets into the body: from the ``##`` to the next ``##`` (or the
    body's end), so a writer can replace one block and leave every other byte alone.
    """

    title: str
    raw: str
    line: int
    start: int
    end: int


def split(body: str, source_file: str, first_line: int) -> list[Block]:
    """Cut ``body`` (which starts on file line ``first_line``) into blocks."""
    headings = list(_HEADING.finditer(body))
    if not headings:
        raise ParseError(f"{source_file}: no '##' blocks found")

    blocks: list[Block] = []
    for i, heading in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(body)
        line = first_line + body.count("\n", 0, heading.start())
        blocks.append(
            Block(heading.group("title"), body[heading.end() : end], line, heading.start(), end)
        )
    return blocks


def extract_tags(raw: str) -> tuple[str, ...]:
    """The tags on the block's ``tags: [a, b]`` line, in order; empty when there is none."""
    match = _TAGS_LINE.search(raw)
    if match is None:
        return ()
    return tuple(tag.strip() for tag in match.group("tags").split(",") if tag.strip())


def prose(raw: str) -> str:
    """``raw`` without its tags line, stripped: the paragraph a reader sees."""
    return _TAGS_LINE.sub("", raw).strip()


def compose(*, context: str | None, title: str, tags: tuple[str, ...], prose: str) -> str:
    """Build the text that actually gets embedded.

    Requirement queries are terse ("5+ years of React"), so the context — an
    employer or a project name — and the tags are folded in. Prose alone
    matches them poorly.
    """
    headline = f"{context} — {title}" if context else title
    lines = [headline]
    if tags:
        lines.append(f"tags: {', '.join(tags)}")
    lines.append(prose)
    return "\n".join(lines)
