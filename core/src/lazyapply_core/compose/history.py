"""The jobs a posting did not ask about.

The plan was built from matched evidence alone, so a job that answered nothing
left the page. On a real career that removed three jobs and showed a reader
five unexplained years: a worse CV than any weak bullet.

Each such job gets one line, written from its own evidence and checked like any
other. "Each job" means each one ``compose.cutoff`` keeps: history runs first and
the cutoff then removes the oldest, so a long career is not printed in full. A
project gets none -- leaving one out opens no gap. A job with no evidence at all
still cannot appear, because there is nothing to write from.
"""

from __future__ import annotations

from collections.abc import Collection

from lazyapply_core.domain import Evidence, EvidenceKind, PlanEntry, Profile
from lazyapply_core.ingest.slug import slugify

HISTORY_ID = "work_history"
"""Stands where a requirement id goes. No posting extracts it, so the coverage
check, which reads must-haves, never waits for it."""

HISTORY_RANK = 4
"""Below every matched requirement, which run 0 to 3."""


def history_entries(
    planned: Collection[str], *, profile: Profile, evidence: tuple[Evidence, ...]
) -> dict[str, list[PlanEntry]]:
    """One entry for each profile job missing from ``planned``, by position id."""
    missing: dict[str, list[PlanEntry]] = {}
    for position in profile.positions:
        position_id = slugify(position.company)
        ids = tuple(
            sorted(
                block.evidence_id
                for block in evidence
                if block.position_id == position_id and block.kind is EvidenceKind.EMPLOYMENT
            )
        )
        if position_id not in planned and ids:
            entry = PlanEntry(requirement_id=HISTORY_ID, evidence_ids=ids, rank=HISTORY_RANK)
            missing[position_id] = [entry]

    return missing
