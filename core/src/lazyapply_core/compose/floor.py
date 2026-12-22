"""The projects a posting never asked about, brought onto the page anyway.

A project appeared only if a requirement matched its evidence, so a posting
that matched one project (or none) printed a CV with almost no projects while
the profile held strong ones. This stage promotes the best-ranked unplanned
projects until the plan holds ``MIN_PROJECTS``. Which are best is the model's
judgment (``compose.rank``); *whether* and *how many* is code.

Promotion happens after the quota, not inside ``build_plan``: grouping stays
testable without a rule about what the page should contain, and the quota's
own tests keep saying what they said. The cost is that a promoted project is
not counted against ``MAX_TOTAL_BULLETS``, so the trim loop may have to
remove something. That is the loop's job.

A promoted project's bullets rank ``FILL_RANK``: below every matched
requirement and below a job's history line. Ranked 0 they would outlast
must-have bullets in the trim loop. Ranked above history, as they once were,
a project nobody asked about cost the page its hobbies line, a job's line and
a real bullet before it was itself trimmed. On a full page the project goes
first and the link line (``compose.link_line``) is what keeps it visible, so
the floor guarantees a name, not prose.
"""

from __future__ import annotations

from lazyapply_core.compose.base import ProjectDigest
from lazyapply_core.compose.history import HISTORY_RANK
from lazyapply_core.compose.plan import position_plan
from lazyapply_core.compose.quota import PROJECT_BULLETS
from lazyapply_core.config import MIN_PROJECTS
from lazyapply_core.domain import Evidence, EvidenceKind, PlanEntry, Profile, SelectionPlan

FILL_PREFIX = "project_fill_"
"""Stands where a requirement id goes, numbered per block. Distinct ids because
``compose.content`` ranks a bullet by its id: two lines under one id are two
lines the model cannot tell apart."""

FILL_RANK = HISTORY_RANK + 1
"""Past every matched requirement and every history line, so the trim loop
removes these first; see the module docstring."""


def is_fill_id(requirement_id: str) -> bool:
    return requirement_id.startswith(FILL_PREFIX)


def unplanned_projects(
    plan: SelectionPlan, evidence: tuple[Evidence, ...]
) -> tuple[ProjectDigest, ...]:
    """Projects in ``evidence`` that no position of ``plan`` covers, in file order."""
    planned = {position.position_id for position in plan.positions}
    blocks: dict[str, list[Evidence]] = {}
    for block in evidence:
        if block.kind is EvidenceKind.PROJECT and block.position_id not in planned:
            blocks.setdefault(block.position_id, []).append(block)

    return tuple(
        ProjectDigest(
            position_id=position_id,
            name=group[0].context or position_id,
            blocks=tuple(_block_line(block) for block in group),
        )
        for position_id, group in blocks.items()
    )


def apply_floor(
    plan: SelectionPlan,
    *,
    order: tuple[str, ...],
    profile: Profile,
    evidence: tuple[Evidence, ...],
    minimum: int = MIN_PROJECTS,
) -> SelectionPlan:
    """Record ``order`` and promote projects until the plan has ``minimum``.

    Promotes in ``order``; an id with no evidence is skipped. Never removes or
    changes a position that is already planned.
    """
    promoted = plan.model_copy(update={"project_order": order})
    count = sum(position.kind is EvidenceKind.PROJECT for position in promoted.positions)

    for position_id in order:
        if count >= minimum:
            break
        before = len(promoted.positions)
        promoted = promote(promoted, position_id, profile=profile, evidence=evidence)
        count += len(promoted.positions) - before

    return promoted


def promote(
    plan: SelectionPlan, position_id: str, *, profile: Profile, evidence: tuple[Evidence, ...]
) -> SelectionPlan:
    """``plan`` with one more project, written about from its first blocks.

    Returns ``plan`` unchanged if the project is already planned or has no
    evidence.
    """
    if any(position.position_id == position_id for position in plan.positions):
        return plan

    blocks = [
        block
        for block in evidence
        if block.kind is EvidenceKind.PROJECT and block.position_id == position_id
    ][:PROJECT_BULLETS]
    if not blocks:
        return plan

    entries = [
        PlanEntry(
            requirement_id=f"{FILL_PREFIX}{index}",
            evidence_ids=(block.evidence_id,),
            rank=FILL_RANK,
        )
        for index, block in enumerate(blocks, start=1)
    ]
    by_id = {block.evidence_id: block for block in evidence}
    position = position_plan(position_id, entries, by_id=by_id, profile=profile)

    return plan.model_copy(update={"positions": (*plan.positions, position)})


def _block_line(block: Evidence) -> str:
    tags = f" [{', '.join(block.tags)}]" if block.tags else ""
    return f"{block.title}{tags}"
