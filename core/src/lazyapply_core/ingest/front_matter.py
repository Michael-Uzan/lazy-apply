"""Reading the YAML front matter of an evidence file.

Every problem found here is raised, never worked around. A kind that quietly falls back,
a link that is dropped or a date that is guessed would change what the file says about the
owner without telling them, and a CV is read by someone who cannot ask what was meant.
"""

from __future__ import annotations

import re
from typing import Any

import yaml
from pydantic import TypeAdapter, ValidationError

from lazyapply_core.domain import AiKind, EvidenceKind, Link
from lazyapply_core.ingest.errors import ParseError

_FRONT_MATTER = re.compile(r"\A---\r?\n(?P<meta>.*?)\r?\n---[ \t]*\r?\n", re.DOTALL)


def split(text: str, source_file: str) -> tuple[dict[str, Any], str, int]:
    """Return the front matter mapping, the body after it, and the body's 1-based start line."""
    match = _FRONT_MATTER.match(text)
    if match is None:
        raise ParseError(f"{source_file}: missing YAML front matter (a '---' block at the top)")

    try:
        loaded = yaml.safe_load(match.group("meta")) or {}
    except (yaml.YAMLError, ValueError) as exc:  # ValueError: a date such as 2022-13-45
        problem = getattr(exc, "problem", None) or exc
        raise ParseError(f"{source_file}: front matter cannot be read: {problem}") from exc
    if not isinstance(loaded, dict):
        raise ParseError(f"{source_file}: front matter must be a mapping of keys to values")

    body_line = text.count("\n", 0, match.end()) + 1
    return loaded, text[match.end() :], body_line


def read_kind(meta: dict[str, Any], source_file: str) -> EvidenceKind:
    """The ``kind:`` value, employment when absent; an unknown one raises."""
    raw = meta.get("kind")
    if raw is None:
        return EvidenceKind.EMPLOYMENT
    try:
        return EvidenceKind(str(raw))
    except ValueError as exc:
        allowed = ", ".join(k.value for k in EvidenceKind)
        raise ParseError(
            f"{source_file}: unknown kind {str(raw)!r} (expected one of: {allowed})"
        ) from exc


def read_ai(meta: dict[str, Any], source_file: str) -> AiKind | None:
    """The ``ai:`` value, None when absent; an unknown one raises."""
    raw = meta.get("ai")
    if raw is None:
        return None
    try:
        return AiKind(str(raw))
    except ValueError as exc:
        allowed = ", ".join(kind.value for kind in AiKind)
        raise ParseError(
            f"{source_file}: unknown ai {str(raw)!r} (expected one of: {allowed})"
        ) from exc


def read_links(meta: dict[str, Any], source_file: str) -> tuple[Link, ...]:
    """Parse the ``links:`` mapping, preserving author order.

    Order is the author's call — "Code" before "App" reads better than
    alphabetical — so the YAML mapping order is kept rather than sorted.
    """
    raw = meta.get("links")
    if raw is None:
        return ()
    if not isinstance(raw, dict):
        raise ParseError(f"{source_file}: 'links' must be a mapping of label to URL")

    links: list[Link] = []
    for label, url in raw.items():
        try:
            links.append(Link.model_validate({"label": str(label), "url": str(url)}))
        except ValidationError as exc:
            raise ParseError(f"{source_file}: invalid link {str(label)!r}: {url!r}") from exc
    return tuple(links)


def validate(adapter: TypeAdapter[Any], value: Any, field: str, source_file: str) -> Any:
    """``value`` through ``adapter`` (None passes); a bad one raises naming ``field``.

    The message says "date" because its callers are start, end and year.
    """
    if value is None:
        return None
    try:
        return adapter.validate_python(str(value))
    except ValidationError as exc:
        raise ParseError(f"{source_file}: invalid {field} date {value!r}") from exc
