"""The stored CV a revision starts from, or the plain reason there is none.

Three callers need "the current version, usable for a revision": ``revise_cv``,
``available_moves`` and ``undo_cv``. Each refusing in its own words would give
a user three sentences for one situation, so it is written once.

A CV stored before revisions existed has no per-line provenance, and
``CvStore`` reads it as a miss, so "not found" and "too old" are one case and
one message: generate it again. The same message covers evidence that has
changed since: a CV citing a block the pack no longer holds is stale, and the
fix is the same.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.compose.revise.refused import RevisionRefused
from lazyapply_core.compose.store import StoredCv
from lazyapply_core.domain import Evidence
from lazyapply_core.service.deps import Deps

_REGENERATE = "generate this CV again with `lazyapply cv`"


def current_cv(plan_key: str, *, deps: Deps) -> StoredCv:
    """The live version of ``plan_key``.

    Raises:
        RevisionRefused: nothing is stored under the key, or what is stored
            predates revisions.
    """
    stored = deps.cvs.get(plan_key)
    if stored is None:
        raise RevisionRefused(f"no revisable CV is stored under {plan_key!r}; {_REGENERATE}")

    return stored


def revisable_cv(plan_key: str, evidence: Mapping[str, Evidence], *, deps: Deps) -> StoredCv:
    """``current_cv``, and every block it cites is still in ``evidence``."""
    stored = current_cv(plan_key, deps=deps)
    cited = {eid for bullet in stored.content.all_bullets for eid in bullet.evidence_ids}
    if not cited <= evidence.keys():
        raise RevisionRefused(f"the evidence this CV cites has changed; {_REGENERATE}")

    return stored
