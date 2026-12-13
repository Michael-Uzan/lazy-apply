"""A revised line may cite only the blocks it was offered.

``verify_content`` asks whether a cited block *exists*, which is the right
question for a first draft: the composer is handed the whole pack because a
line may legitimately draw on a block retrieved for another requirement. A
revision is narrower. The model was shown specific blocks, so a block outside
them -- another employer's story, say -- exists, passes every check there, and
is exactly the failure a revision can introduce. The question is one set
membership, and it is asked here rather than by loosening the first.
"""

from __future__ import annotations

from lazyapply_core.compose.schema import ComposedBullet
from lazyapply_core.domain import Evidence, Violation, ViolationKind


def verify_offered(
    bullet: ComposedBullet, *, offered: tuple[Evidence, ...], position_id: str
) -> tuple[Violation, ...]:
    """A citation violation for each cited id that was not in ``offered``."""
    allowed = {block.evidence_id for block in offered}

    return tuple(
        Violation(
            kind=ViolationKind.CITATION,
            position_id=position_id,
            detail=f"{bullet.requirement_id}: cites {evidence_id!r}, which this line was not shown",
        )
        for evidence_id in bullet.evidence_ids
        if evidence_id not in allowed
    )
