"""A stored CV as the rows the review pane lists, in the PDF's order.

Pure, so the order and the target each row carries are tested with no screen.
The page interleaves two sources -- ``profile.json`` (name, contact, the entry
heads, education, hobbies) and the model's prose (summary, bullets, project
lines) -- and the pane must read like the page, so the rows follow the
template's order rather than grouping by source.

A row's ``spec`` is the target the service offered for it, read off
``Moves``, never worked out here: a row the service offered nothing for has
an empty spec and no key revises it. Bullets are matched to targets by their
text, because a target's label *is* its line; projects by their label.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from enum import StrEnum

from lazyapply_core.compose.render.assemble import contact_items
from lazyapply_core.domain import CvBullet, CvContent, CvEntry, Link, Move, Profile, TargetKind
from lazyapply_core.service import Moves


class RowKind(StrEnum):
    SUMMARY = "summary"
    BULLET = "bullet"
    PROJECT = "project"
    FACT = "fact"
    """From ``profile.json``, or built by code from it: never revised here."""


@dataclass(frozen=True)
class Row:
    spec: str
    """The service's target for this row, ``""`` when it offered none."""
    kind: RowKind
    section: str
    text: str
    links: tuple[Link, ...] = ()
    period: str = ""
    detail: str = ""
    heading: bool = False
    """An entry's head line (who, when, what) rather than a line of prose."""
    answers: str = ""
    """The requirement id a bullet was written for."""
    cites: tuple[str, ...] = ()
    rank: int | None = None


def build_rows(content: CvContent, profile: Profile, moves: Moves) -> tuple[Row, ...]:
    """Every selectable line of the CV, top to bottom as the PDF prints it."""
    bullet_specs: dict[str, deque[str]] = defaultdict(deque)
    project_specs: dict[str, str] = {}
    link_specs: dict[str, str] = {}
    for item in moves.targets:
        if item.target.kind is TargetKind.BULLET:
            bullet_specs[item.label].append(item.target.spec())
        elif item.target.kind is TargetKind.PROJECT and Move.PROMOTE in item.moves:
            link_specs[item.label] = item.target.spec()
        elif item.target.kind is TargetKind.PROJECT:
            project_specs[item.label] = item.target.spec()
    summary_spec = (
        "summary" if any(t.target.kind is TargetKind.SUMMARY for t in moves.targets) else ""
    )

    rows = [*_contact(profile), Row(summary_spec, RowKind.SUMMARY, "summary", content.summary)]
    for entry in content.experience:
        rows.append(_head(entry, "experience"))
        rows.extend(_bullet(bullet, "experience", bullet_specs) for bullet in entry.bullets)
    rows.extend(_education(profile))
    for entry in content.projects:
        head = _head(entry, "projects")
        spec = project_specs.get(entry.label, "")
        rows.append(Row(**{**head.__dict__, "spec": spec, "kind": RowKind.PROJECT}))
        rows.extend(_bullet(bullet, "projects", bullet_specs) for bullet in entry.bullets)
    rows.extend(_more_projects(content.more_projects, link_specs))
    if profile.hobbies:
        rows.append(Row("", RowKind.FACT, "hobbies", profile.hobbies))

    return tuple(rows)


def _contact(profile: Profile) -> list[Row]:
    items = contact_items(profile)
    links = tuple(
        Link.model_validate({"label": item.label, "url": item.url}) for item in items if item.url
    )
    line = " | ".join(item.label for item in items)

    return [
        Row("", RowKind.FACT, "contact", profile.name, heading=True),
        Row("", RowKind.FACT, "contact", line, links=links),
    ]


def _head(entry: CvEntry, section: str) -> Row:
    own = (Link(label=entry.label, url=entry.url),) if entry.url else ()
    detail = " ".join(part for part in (entry.detail, f"({entry.ai})" if entry.ai else "") if part)

    return Row(
        "",
        RowKind.FACT,
        section,
        entry.label,
        links=own + entry.links,
        period=entry.period,
        detail=detail,
        heading=True,
    )


def _bullet(bullet: CvBullet, section: str, specs: dict[str, deque[str]]) -> Row:
    waiting = specs.get(bullet.text)
    spec = waiting.popleft() if waiting else ""

    return Row(
        spec,
        RowKind.BULLET,
        section,
        bullet.text,
        answers=bullet.requirement_id,
        cites=bullet.evidence_ids,
        rank=bullet.rank,
    )


def _education(profile: Profile) -> list[Row]:
    return [
        Row(
            "",
            RowKind.FACT,
            "education",
            item.institution,
            links=(Link(label=item.institution, url=item.url),) if item.url else (),
            period=item.graduated[:4],
            detail=f"{item.degree}, {item.honours}" if item.honours else item.degree,
            heading=True,
        )
        for item in profile.education
    ]


def _more_projects(entries: tuple[CvEntry, ...], specs: dict[str, str]) -> list[Row]:
    """One row per link-line name, so a name can be selected and promoted.

    Printed as one line, listed as one row each: the pane is where a person
    picks a project, and a single row cannot say which of them.
    """
    return [
        Row(
            specs.get(entry.label, ""),
            RowKind.PROJECT if entry.label in specs else RowKind.FACT,
            "projects",
            entry.label,
            links=entry.links,
            detail="named on the link line",
        )
        for entry in entries
    ]
