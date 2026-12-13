"""Which block ``DIFFERENT_EXAMPLE`` shows: chosen by code, written by the model.

The move exists for a line whose example the user does not like. The choice of
the new one is retrieval, not generation: embed the requirement the line
answers, search the profile's evidence, and take the best block of the same
position that is not already on the page. The model then writes a line from
that one block and cannot reach for another -- ``verify_offered`` holds it to
exactly what it was shown.

Searched without a score floor, for the reason ``retrieve`` has none: scores in
this system are not calibrated, so "good enough" would be a number invented
here. Best first is all that is asked of it.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.compose.revise.run import OtherBlocks
from lazyapply_core.domain import Evidence, Profile, Role
from lazyapply_core.service.deps import Deps


def other_blocks_for(
    *, role: Role, profile: Profile, evidence: Mapping[str, Evidence], deps: Deps
) -> OtherBlocks:
    """A finder bound to this posting's requirements and this profile's store."""
    requirements = {requirement.id: requirement for requirement in role.requirements}

    def find(requirement_id: str, position_id: str, taken: frozenset[str]) -> tuple[Evidence, ...]:
        requirement = requirements.get(requirement_id)
        if requirement is None:
            return ()

        vector = deps.embedder.embed_query(requirement.text)
        everything = deps.store.count(profile_id=profile.profile_id)
        hits = deps.store.search(vector, limit=everything, profile_id=profile.profile_id)
        same = [
            evidence[hit.evidence.evidence_id]
            for hit in hits
            if hit.evidence.position_id == position_id
            and hit.evidence.evidence_id not in taken
            and hit.evidence.evidence_id in evidence
        ]

        return tuple(same[:1])

    return find
