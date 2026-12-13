"""Ordering the profile's unplanned projects for a role.

The model supplies one thing: an order. Everything that could go wrong with an
order is closed here in code. An id the model was not offered is an error (it
would otherwise reach the plan as a heading nothing supports); a repeated id is
an error; an id it left out is appended in the order it was offered, so the
result is always a permutation of the candidates and the same inputs give the
same answer.

Cached per exact prompt, like every other model answer here, because the model
is not a pure function: two runs of one posting must not print two CVs.
"""

from __future__ import annotations

from lazyapply_core.compose.base import Composer, CompositionError, ProjectDigest
from lazyapply_core.compose.cache import ProjectRankCache
from lazyapply_core.compose.keys import ranking_key
from lazyapply_core.domain import Role


def rank_projects(
    role: Role,
    candidates: tuple[ProjectDigest, ...],
    *,
    composer: Composer,
    cache: ProjectRankCache | None,
) -> tuple[str, ...]:
    """Position ids of ``candidates``, best fit for ``role`` first.

    Raises:
        CompositionError: if the model named an id it was not offered, or one
            twice.
    """
    if not candidates:
        return ()

    key = ranking_key(role.role_id, candidates, model_id=composer.model_id)
    ranked = cache.get(key) if cache is not None else None
    if ranked is None:
        ranked = composer.rank_projects(role, candidates)
        if cache is not None:
            cache.put(key, ranked)

    offered = [digest.position_id for digest in candidates]
    chosen: list[str] = []
    for pick in ranked.order:
        if pick.position_id not in offered:
            raise CompositionError(f"the ranking named {pick.position_id!r}, which was not offered")
        if pick.position_id in chosen:
            raise CompositionError(f"the ranking named {pick.position_id!r} twice")
        chosen.append(pick.position_id)

    return (*chosen, *(position_id for position_id in offered if position_id not in chosen))
