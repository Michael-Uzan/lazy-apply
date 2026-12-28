"""Parsing hand-authored evidence markdown into Evidence objects.

File shape — YAML front matter describing the context, then one ``##`` block
per self-contained claim:

    ---
    company: Northwind Trading
    role: Senior Full-Stack Engineer
    start: 2022-03
    end: present
    ---

    ## Real-time trading dashboard
    tags: [react, typescript]

    Rebuilt the dashboard as a React application.

Every problem this module can detect is raised, never worked around. A block
that silently parses wrong becomes a wrong vector, which becomes a retrieval
miss nobody can explain weeks later.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from lazyapply_core.domain import (
    EndDate,
    Evidence,
    EvidenceKind,
    YearMonth,
    make_evidence_id,
)
from lazyapply_core.domain.evidence import Year
from lazyapply_core.hashing import content_hash
from lazyapply_core.ingest import blocks, front_matter, words
from lazyapply_core.ingest.blocks import Block
from lazyapply_core.ingest.errors import ParseError
from lazyapply_core.ingest.slug import slugify

__all__ = ["ParseError", "parse_evidence"]

_YEAR_MONTH = TypeAdapter(YearMonth)
_END_DATE = TypeAdapter(EndDate)
_YEAR = TypeAdapter(Year)


def parse_evidence(text: str, *, source_file: str) -> tuple[Evidence, ...]:
    """Parse one evidence markdown document.

    Args:
        text: Full file contents.
        source_file: Path recorded on each Evidence and used, via its stem, as
            the first half of every evidence id.

    Raises:
        ParseError: on missing front matter, no blocks, duplicate titles,
            empty bodies, or malformed dates. A block's error names its line.
    """
    meta, body, body_line = front_matter.split(text, source_file)
    file_slug = slugify(Path(source_file).stem)
    parts = blocks.split(body, source_file, body_line)

    evidence = tuple(
        _build(block, meta=meta, file_slug=file_slug, source_file=source_file) for block in parts
    )
    _reject_duplicate_ids(evidence, parts, source_file)
    return evidence


def _build(
    block: Block,
    *,
    meta: dict[str, Any],
    file_slug: str,
    source_file: str,
) -> Evidence:
    title = block.title
    where = f"{source_file} line {block.line}"
    try:
        raw = words.strip(block.raw)
    except ValueError as exc:
        raise ParseError(f"{where}: block '{title}' {exc}") from exc
    tags = blocks.extract_tags(raw)
    prose = blocks.prose(raw)
    if not prose:
        raise ParseError(f"{where}: block '{title}' has an empty body")

    try:
        title_slug = slugify(title)
    except ValueError as exc:
        raise ParseError(f"{where}: {exc}") from exc

    kind = front_matter.read_kind(meta, source_file)
    company = _as_str(meta.get("company"))
    name = _as_str(meta.get("name"))

    if kind is EvidenceKind.PROJECT and not name:
        raise ParseError(f"{source_file}: project evidence needs a 'name' in its front matter")

    context = name if kind is EvidenceKind.PROJECT else company
    position_id = file_slug
    if context:
        try:
            position_id = slugify(context)
        except ValueError as exc:
            word = "name" if kind is EvidenceKind.PROJECT else "company"
            raise ParseError(
                f"{source_file}: {word} has no usable characters for an id: {context!r}"
            ) from exc
    composed = blocks.compose(context=context, title=title, tags=tags, prose=prose)

    return Evidence(
        evidence_id=make_evidence_id(file_slug, title_slug),
        title=title,
        body=prose,
        composed_text=composed,
        content_hash=content_hash(composed),
        kind=kind,
        company=company,
        name=name,
        links=front_matter.read_links(meta, source_file),
        position_id=position_id,
        role=_as_str(meta.get("role")),
        start=front_matter.validate(_YEAR_MONTH, meta.get("start"), "start", source_file),
        end=front_matter.validate(_END_DATE, meta.get("end"), "end", source_file),
        year=front_matter.validate(_YEAR, _as_str(meta.get("year")), "year", source_file),
        tagline=_as_str(meta.get("tagline")),
        ai=front_matter.read_ai(meta, source_file),
        tags=tags,
        source_file=source_file,
    )


def _as_str(value: Any) -> str | None:
    return None if value is None else str(value)


def _reject_duplicate_ids(
    evidence: tuple[Evidence, ...], parts: list[Block], source_file: str
) -> None:
    seen: set[str] = set()
    for ev, block in zip(evidence, parts, strict=True):
        if ev.evidence_id in seen:
            raise ParseError(f"{source_file} line {block.line}: duplicate block title '{ev.title}'")
        seen.add(ev.evidence_id)
