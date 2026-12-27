"""Putting a revised line on a stored page.

Pure surgery on a ``CvContent``: no model, no verifier, no render. A revision
changes a bullet's words, drops a bullet or a project, brings a link-line
project onto the page, or replaces the summary, and nothing else on the page.
Rank, budget, requirement id, heading, period and links are never read from a
model's answer, so none of them can move here. The words and the ids a line
cites are the only things a revision may set, and ``verify_content`` judges
both afterwards.

A dropped bullet re-budgets the entry it leaves. A project's first line is its
*what* and the rest are its *how*, by position, so dropping the first would
leave a *how* paragraph in the *what* slot and its three-line budget in a
two-line one. An entry left with no bullets goes too: a heading with nothing
under it is a formatting bug, the same rule ``compose.content`` applies.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.compose.content import budget_for
from lazyapply_core.compose.revise.locate import Section, find_entry
from lazyapply_core.domain import CvContent, CvEntry, Evidence, Target


def replace_bullet(
    content: CvContent,
    evidence: Mapping[str, Evidence],
    target: Target,
    *,
    text: str,
    evidence_ids: tuple[str, ...],
) -> CvContent:
    """The bullet at ``target`` with new words and the blocks they came from."""
    section, index, entry = _entry(content, evidence, target)
    place = _place(entry, target)
    bullet = entry.bullets[place].model_copy(update={"text": text, "evidence_ids": evidence_ids})
    bullets = (*entry.bullets[:place], bullet, *entry.bullets[place + 1 :])

    return _with(content, section, index, entry.model_copy(update={"bullets": bullets}))


def drop_bullet(content: CvContent, evidence: Mapping[str, Evidence], target: Target) -> CvContent:
    """The page without the bullet at ``target``."""
    section, index, entry = _entry(content, evidence, target)
    place = _place(entry, target)
    kept = (*entry.bullets[:place], *entry.bullets[place + 1 :])
    if not kept:
        return _with(content, section, index, None)

    is_project = section == "projects"
    rebudgeted = tuple(
        bullet.model_copy(update={"budget": budget_for(is_project, number)})
        for number, bullet in enumerate(kept)
    )

    return _with(content, section, index, entry.model_copy(update={"bullets": rebudgeted}))


def drop_project(content: CvContent, evidence: Mapping[str, Evidence], target: Target) -> CvContent:
    """The page without the project at ``target``, bullets and heading."""
    section, index, _ = _entry(content, evidence, target)

    return _with(content, section, index, None)


def promote_project(content: CvContent, entry: CvEntry, *, label: str) -> CvContent:
    """The page with ``entry`` as the last project and ``label`` off the link line."""
    named = tuple(more for more in content.more_projects if more.label != label)

    return content.model_copy(
        update={"projects": (*content.projects, entry), "more_projects": named}
    )


def replace_summary(content: CvContent, text: str) -> CvContent:
    return content.model_copy(update={"summary": text})


def _entry(
    content: CvContent, evidence: Mapping[str, Evidence], target: Target
) -> tuple[Section, int, CvEntry]:
    if target.position_id is None:
        raise ValueError(f"a {target.kind.value} target has no position")
    section, index = find_entry(content, evidence, target.position_id)

    return section, index, getattr(content, section)[index]


def _place(entry: CvEntry, target: Target) -> int:
    place = target.index
    if place is None or place >= len(entry.bullets):
        raise ValueError(f"{entry.label} has no line {place}")

    return place


def _with(content: CvContent, section: Section, index: int, entry: CvEntry | None) -> CvContent:
    entries: tuple[CvEntry, ...] = getattr(content, section)
    swapped = () if entry is None else (entry,)

    return content.model_copy(update={section: (*entries[:index], *swapped, *entries[index + 1 :])})
