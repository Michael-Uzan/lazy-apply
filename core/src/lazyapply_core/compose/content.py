"""SelectionPlan + composed bullets -> CvContent.

The join between what the composer wrote and what the renderer lays out, and
the place where code takes back every decision the model was not asked to
make:

- **Rank** comes from the plan entry the bullet answers, never from the
  model and never from the order it answered in. Rank is what the trim loop
  drops by, so a model-chosen rank would let the model decide what survives a
  one-page budget.
- **Budget** is assigned from the position's kind and the bullet's place in
  the list: an employment line is a ``bullet``, a project's first line is its
  ``project_what`` and the rest are ``project_how``. The model is told to
  write the *what* line first rather than asked to label it, because a model
  that labels its own budget can relabel a five-line paragraph as a two-line
  one.
- **Label, period, detail, url, links** are copied off the ``PositionPlan``,
  which ``compose.plan`` sourced from ``profile.json``. No field of the
  model's output is ever consulted for a hard fact.

Order on the page is newest first. The plan groups by whichever requirement
matched first, which is an artefact of the FitReport rather than an order
anyone reads a CV in.
"""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import HttpUrl

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.domain import (
    CvBullet,
    CvContent,
    CvEntry,
    EvidenceKind,
    PositionPlan,
    SelectionPlan,
)


def build_content(
    plan: SelectionPlan,
    *,
    bullets: Mapping[str, PositionBullets],
    summary: str,
    more_projects: tuple[CvEntry, ...] = (),
) -> CvContent:
    """Assemble the renderer's input from the plan and the written prose.

    Args:
        plan: what was asked for, with the hard facts and the ranks.
        bullets: what was written, keyed by ``position_id``. A position absent
            from this mapping, or present with an empty list, is left off the
            page -- a heading with nothing under it is a formatting bug.
        summary: the opening paragraph, already written.
        more_projects: the link line's entries, from ``compose.link_line``.

    Raises:
        CompositionError: if a bullet answers a requirement its position was
            never asked about.
    """
    experience: list[CvEntry] = []
    projects: list[CvEntry] = []

    for position in plan.positions:
        written = bullets.get(position.position_id)
        if written is None or not written.bullets:
            continue

        entry = _entry(position, written)
        target = projects if position.kind is EvidenceKind.PROJECT else experience
        target.append(entry)

    return CvContent(
        summary=summary,
        experience=_newest_first(experience),
        projects=_newest_first(projects),
        more_projects=more_projects,
    )


def _entry(position: PositionPlan, written: PositionBullets) -> CvEntry:
    """One CV heading, with its bullets ranked and budgeted by code."""
    ranks = {entry.requirement_id: entry.rank for entry in position.entries}
    is_project = position.kind is EvidenceKind.PROJECT

    cv_bullets: list[CvBullet] = []
    for index, bullet in enumerate(written.bullets):
        rank = ranks.get(bullet.requirement_id)
        if rank is None:
            raise CompositionError(
                f"{position.position_id}: a bullet answers "
                f"{bullet.requirement_id!r}, which this position was never "
                f"asked about -- it has no rank to inherit, so the trim loop "
                f"could not order it against the rest of the page"
            )
        cv_bullets.append(
            CvBullet(
                text=bullet.text,
                rank=rank,
                budget=budget_for(is_project, index),
                requirement_id=bullet.requirement_id,
                evidence_ids=tuple(bullet.evidence_ids),
            )
        )

    return CvEntry(
        label=position.label,
        url=position.url or _project_url(position),
        period=position.period,
        detail=position.detail,
        ai=position.ai,
        links=position.links,
        bullets=tuple(cv_bullets),
    )


def _project_url(position: PositionPlan) -> HttpUrl | None:
    """A project's own name links to its first link -- the repository.

    The docx spells this out: "Project name (hyperlink to Gitbhub)". An
    employer's URL comes from ``profile.json``; a project has no
    ``Profile.position``, so the only URL it owns is the one its evidence
    front matter declares, and the first one is the Code link by the author's
    own ordering.

    Reusing a URL the entry already carries in ``links`` rather than inventing
    one keeps the link-fidelity check satisfied for free: ``verify.layout``
    compares *sets* of URLs, so pointing a second anchor at an address already
    expected adds nothing to either side.
    """
    if position.kind is not EvidenceKind.PROJECT or not position.links:
        return None
    return position.links[0].url


def budget_for(is_project: bool, index: int) -> str:
    """Which ``layout.BUDGET`` entry limits this line.

    Employment lines are all ``bullet``. A project's first line is its *what*
    -- what the thing is -- and the rest are *how* it was built; the template
    budgets those at two and three lines respectively. Position in the list
    decides it rather than a field on the schema: see the module docstring.
    """
    if not is_project:
        return "bullet"
    return "project_what" if index == 0 else "project_how"


def _newest_first(entries: list[CvEntry]) -> tuple[CvEntry, ...]:
    """Most recent first by period, ties keeping the order the plan gave.

    ``period`` is "2024 - present" or "2021 - 2023", so a reverse string sort
    orders by start year and puts an open-ended job ahead of a finished one
    that began the same year ("p" sorts after any digit). ``sorted`` is
    stable, so two positions with identical periods -- two jobs held at once,
    which this profile really has -- keep plan order rather than swapping
    between runs and so between cache entries.
    """
    return tuple(sorted(entries, key=lambda entry: entry.period, reverse=True))
