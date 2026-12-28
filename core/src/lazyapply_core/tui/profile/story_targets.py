"""Where a new story is written, and what a new file starts with. No widgets.

The picker asks the owner which job or project; this module turns the answer into a file and
the front matter that file needs, so the screen never builds either by hand. A job's front
matter is copied from ``profile.json`` (company, role, dates): the first design asked for them
again on this tab and the two drifted, which is what "positions and evidence stay in step" is
meant to prevent. A job's file is found by the company in its front matter, never by its name,
because the owner may have named it anything; a name is only the default for a file made here.

A project is made here with only what a project file needs: a name, and a year, tagline and
link if given. A bare address gets ``https://`` as on the hard-facts tab, by the same function.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from lazyapply_core.domain import EvidenceKind, Profile
from lazyapply_core.domain.links import Link
from lazyapply_core.ingest import front_matter
from lazyapply_core.ingest.errors import ParseError
from lazyapply_core.ingest.slug import slugify
from lazyapply_core.tui.profile.evidence_menu import READ_ERRORS
from lazyapply_core.tui.profile.facts_menu import FieldError, is_bare_address

LINK_LABEL = "Link"
"""The label a project link is given: the picker asks for one address and no label."""

_YEAR = re.compile(r"\d{4}")


@dataclass(frozen=True)
class Choice:
    """One place a story can go: a row in the picker, the file, and the front matter it needs."""

    label: str
    target: Path
    front: dict[str, Any] | None
    """The front matter of a file that does not exist yet; ``None`` when the file does."""
    heading: str
    """The company or project name the story is listed under."""


def position_choices(evidence_dir: Path, profile: Profile) -> tuple[Choice, ...]:
    """One choice per position, in the profile's order."""
    filed = _files_by_company(evidence_dir)
    choices: list[Choice] = []
    for position in profile.positions:
        slug = slugify(position.company)
        label = f"{position.company} \N{EM DASH} {position.title}"
        if slug in filed:
            choices.append(Choice(label, filed[slug], None, position.company))
            continue
        front = {
            "company": position.company,
            "role": position.title,
            "start": position.start,
            "end": position.end,
        }
        choices.append(Choice(label, evidence_dir / f"{slug}.md", front, position.company))

    return tuple(choices)


def project_choices(evidence_dir: Path) -> tuple[Choice, ...]:
    """The projects that already have a file, by name."""
    found = [
        Choice(_name_of(path, front), path, None, _name_of(path, front))
        for path, front in _fronts(evidence_dir)
        if _is_project(front)
    ]

    return tuple(sorted(found, key=lambda choice: choice.label.lower()))


def new_project(
    evidence_dir: Path, name: str, year: str, tagline: str, link: str
) -> Choice | FieldError:
    """The file for a project the owner just described, or the field that is wrong."""
    name = name.strip()
    if not name:
        return FieldError("name", "Name: give it a name")
    try:
        slug = slugify(name)
    except ValueError:
        return FieldError("name", "Name: use some letters or digits")
    if year.strip() and not _YEAR.fullmatch(year.strip()):
        return FieldError("year", "Year: four digits, like 2024")
    address = _address(link)
    if isinstance(address, FieldError):
        return address
    target = evidence_dir / f"{slug}.md"
    if target.exists():
        return _existing(target, name)
    front: dict[str, Any] = {"kind": "project", "name": name}
    if year.strip():
        front["year"] = int(year.strip())
    if tagline.strip():
        front["tagline"] = tagline.strip()
    if address:
        front["links"] = {LINK_LABEL: address}

    return Choice(name, target, front, name)


def _existing(target: Path, name: str) -> Choice | FieldError:
    """A file already holding this project is reused; any other file of that name is refused."""
    front = _front_of(target)
    if _is_project(front) and _name_of(target, front).lower() == name.lower():
        return Choice(name, target, None, name)

    return FieldError("name", f"Name: a file named {target.name} already exists")


def _address(link: str) -> str | FieldError:
    text = link.strip()
    if not text:
        return ""
    if is_bare_address(text):
        text = f"https://{text}"
    try:
        Link.model_validate({"label": LINK_LABEL, "url": text})
    except ValidationError:
        return FieldError("link", "Link: not a web address, like github.com/you/project")

    return text


def _files_by_company(evidence_dir: Path) -> dict[str, Path]:
    filed: dict[str, Path] = {}
    for path, front in _fronts(evidence_dir):
        company = front.get("company")
        slug = _slug(str(company)) if company else _slug(path.stem)
        if slug is not None and not _is_project(front):
            filed.setdefault(slug, path)

    return filed


def _fronts(evidence_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    return [(path, _front_of(path)) for path in sorted(evidence_dir.glob("*.md"))]


def _front_of(path: Path) -> dict[str, Any]:
    """The file's front matter; empty when it cannot be read, so one broken file blocks nothing."""
    try:
        meta, _, _ = front_matter.split(path.read_text(encoding="utf-8"), path.name)
    except READ_ERRORS:
        return {}

    return meta


def _is_project(front: dict[str, Any]) -> bool:
    try:
        return front_matter.read_kind(front, "") is EvidenceKind.PROJECT
    except ParseError:
        return False


def _name_of(path: Path, front: dict[str, Any]) -> str:
    return str(front.get("name") or path.stem)


def _slug(text: str) -> str | None:
    try:
        return slugify(text)
    except ValueError:
        return None
