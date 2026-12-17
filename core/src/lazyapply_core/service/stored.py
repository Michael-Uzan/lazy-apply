"""The stored CV a revision starts from, or the plain reason there is none.

Three callers need "the current version, usable for a revision": ``revise_cv``,
``available_moves`` and ``undo_cv``. Each refusing in its own words would give
a user three sentences for one situation, so it is written once.

A CV stored before revisions existed has no per-line provenance, and
``CvStore`` reads it as a miss, so "not found" and "too old" are one case and
one message: generate it again. The same message covers evidence that has
changed since: a CV citing a block the pack no longer holds is stale, and the
fix is the same.

Whose CV it is comes first. Every caller has to say which profile it works
for, because a key says nothing to the person typing it, and the evidence
check is no substitute: two profiles of one person can share every block. Asked
here, before that check, the answer names the profile and not the evidence.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.compose.revise.refused import RevisionRefused
from lazyapply_core.compose.store import StoredCv
from lazyapply_core.domain import Evidence
from lazyapply_core.service.deps import Deps

_REGENERATE = "generate this CV again with `lazyapply cv`"


def current_cv(plan_key: str, *, deps: Deps, profile_id: str) -> StoredCv:
    """The live version of ``plan_key``, which belongs to ``profile_id``.

    Raises:
        RevisionRefused: nothing is stored under the key, what is stored
            predates revisions, or it was made for another profile.
    """
    stored = deps.cvs.get(plan_key)
    if stored is None:
        raise RevisionRefused(f"no revisable CV is stored under {plan_key!r}; {_REGENERATE}")

    owner = stored.manifest.profile_id
    if owner is not None and owner != profile_id:
        raise RevisionRefused(f"this CV belongs to profile {owner!r}, not {profile_id!r}")

    return stored


def revisable_cv(
    plan_key: str, evidence: Mapping[str, Evidence], *, deps: Deps, profile_id: str
) -> StoredCv:
    """``current_cv``, and every block it cites is still in ``evidence``."""
    stored = current_cv(plan_key, deps=deps, profile_id=profile_id)
    cited = {eid for bullet in stored.content.all_bullets for eid in bullet.evidence_ids}
    if not cited <= evidence.keys():
        raise RevisionRefused(f"the evidence this CV cites has changed; {_REGENERATE}")

    return stored
