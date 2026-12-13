"""A revision may not take the page's verdict away.

``verify_content`` measures coverage against the selection plan, and a stored
CV does not keep one: the page is all a revision has. The question it can ask
instead is the one the plan was written to guarantee -- each must-have the page
answered before is still answered after. Per requirement rather than per
(requirement, block) pair, because ``DIFFERENT_EXAMPLE`` exists to cite another
block for the same requirement, and a pair check would call every such move a
loss.

A must-have the page never answered is not this check's business; it was
already a decision (the quota, the trim loop) when the CV was made.
"""

from __future__ import annotations

from lazyapply_core.compose.revise.refused import RevisionRefused
from lazyapply_core.domain import CvContent, Requirement, RequirementKind, Role


def unanswered(before: CvContent, after: CvContent, role: Role) -> tuple[Requirement, ...]:
    """The must-haves ``before`` answered and ``after`` does not."""
    wanted = {r.id: r for r in role.requirements if r.kind is RequirementKind.MUST_HAVE}
    answered = {bullet.requirement_id for bullet in before.all_bullets}
    kept = {bullet.requirement_id for bullet in after.all_bullets}

    return tuple(wanted[rid] for rid in wanted if rid in answered and rid not in kept)


def require_covered(before: CvContent, after: CvContent, role: Role) -> None:
    """Raise if ``after`` has lost a must-have that ``before`` answered."""
    lost = unanswered(before, after, role)
    if lost:
        names = ", ".join(f"{r.id} ({r.text})" for r in lost)
        raise RevisionRefused(
            f"that would leave {names} unanswered: no other line on the page covers it"
        )


def must_have_ids(role: Role) -> frozenset[str]:
    return frozenset(r.id for r in role.requirements if r.kind is RequirementKind.MUST_HAVE)
