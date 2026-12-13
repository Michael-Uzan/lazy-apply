"""Where a target sits on a stored page.

A ``Target`` names a position by id and a bullet by its place within that
position's entry, but ``CvEntry`` carries only a label, not an id. The id is
recoverable from the one thing a stored bullet does keep: the blocks it was
written from, each of which knows its position. Both the term list and the
surgery in ``apply`` need that answer, so it is written once here rather than
rediscovered by each and left to disagree.

A bullet with no cited blocks has no position to be found by, so it is never a
slot. ``CvStore`` hands a revision no such CV; this is the second line of
defence, not the first.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, NamedTuple

from lazyapply_core.domain import CvBullet, CvContent, CvEntry, Evidence

Section = Literal["experience", "projects"]


class Slot(NamedTuple):
    """One bullet on the page, with the name a ``Target`` would give it."""

    position_id: str
    place: int
    bullet: CvBullet


def entry_position(entry: CvEntry, evidence: Mapping[str, Evidence]) -> str | None:
    """The position an entry belongs to, read off its first cited block."""
    for bullet in entry.bullets:
        if bullet.evidence_ids:
            return evidence[bullet.evidence_ids[0]].position_id

    return None


def slots(content: CvContent, evidence: Mapping[str, Evidence]) -> list[Slot]:
    """Every bullet that knows what it was written from, in page order."""
    found: list[Slot] = []
    for entry in (*content.experience, *content.projects):
        for place, bullet in enumerate(entry.bullets):
            if bullet.evidence_ids:
                found.append(Slot(evidence[bullet.evidence_ids[0]].position_id, place, bullet))

    return found


def find_entry(
    content: CvContent, evidence: Mapping[str, Evidence], position_id: str
) -> tuple[Section, int]:
    """Which section and place hold ``position_id``'s entry.

    Raises:
        ValueError: if nothing on the page belongs to it.
    """
    for section in ("experience", "projects"):
        for index, entry in enumerate(getattr(content, section)):
            if entry_position(entry, evidence) == position_id:
                return section, index

    raise ValueError(f"no line of {position_id!r} is on this CV")
