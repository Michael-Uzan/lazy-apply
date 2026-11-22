"""FitReport -> SelectionPlan.

The CV's entire shape is decided here, by pure code, before the composer runs.
Three rules:

- A requirement the model scored NONE is excluded. There is no evidence behind
  it, so there is nothing honest to write.
- Entries are grouped by the position their evidence belongs to, because a CV
  is organised by employer, not by requirement.
- Every entry carries a rank, so the trim loop can drop the weakest content
  without asking anything to be rewritten.
"""

from __future__ import annotations

from lazyapply_core.domain import (
    Evidence,
    FitReport,
    MatchStatus,
    PlanEntry,
    PositionPlan,
    Profile,
    RequirementKind,
    Role,
    SelectionPlan,
)

_RANK = {
    (RequirementKind.MUST_HAVE, MatchStatus.STRONG): 0,
    (RequirementKind.MUST_HAVE, MatchStatus.PARTIAL): 1,
    (RequirementKind.NICE_TO_HAVE, MatchStatus.STRONG): 2,
    (RequirementKind.NICE_TO_HAVE, MatchStatus.PARTIAL): 3,
}


def rank_for(kind: RequirementKind, status: MatchStatus) -> int:
    """How important a bullet for this requirement is, 0 being most.

    Raises:
        KeyError: on MatchStatus.NONE, which has no rank because it is never
            written about. Callers filter it out first.
    """
    return _RANK[(kind, status)]


def build_plan(
    *,
    report: FitReport,
    role: Role,
    profile: Profile,
    evidence: tuple[Evidence, ...],
) -> SelectionPlan:
    """Decide what the composer will be asked to write."""
    by_id = {ev.evidence_id: ev for ev in evidence}
    requirements = {req.id: req for req in role.requirements}

    grouped: dict[str, list[PlanEntry]] = {}
    for match in report.matches:
        if match.status is MatchStatus.NONE or not match.evidence_ids:
            continue

        requirement = requirements[match.requirement_id]
        for position_id, ids in _by_position(match.evidence_ids, by_id).items():
            grouped.setdefault(position_id, []).append(
                PlanEntry(
                    requirement_id=match.requirement_id,
                    evidence_ids=ids,
                    rank=rank_for(requirement.kind, match.status),
                )
            )

    positions = tuple(
        _position_plan(position_id, entries, by_id=by_id, profile=profile)
        for position_id, entries in grouped.items()
    )

    return SelectionPlan(
        role_id=report.role_id,
        profile_version=report.profile_version,
        positions=positions,
    )


def _by_position(
    evidence_ids: tuple[str, ...], by_id: dict[str, Evidence]
) -> dict[str, tuple[str, ...]]:
    """Split one match's citations by the position each belongs to.

    A single requirement can be answered by evidence from two employers. On a
    CV that is two bullets under two headings, not one bullet that spans them.
    """
    split: dict[str, list[str]] = {}
    for evidence_id in evidence_ids:
        split.setdefault(by_id[evidence_id].position_id, []).append(evidence_id)
    return {position_id: tuple(ids) for position_id, ids in split.items()}


def _position_plan(
    position_id: str,
    entries: list[PlanEntry],
    *,
    by_id: dict[str, Evidence],
    profile: Profile,
) -> PositionPlan:
    sample = next(ev for ev in by_id.values() if ev.position_id == position_id)
    position = next(
        (p for p in profile.positions if p.company == sample.company),
        None,
    )

    return PositionPlan(
        position_id=position_id,
        label=sample.context or position_id,
        kind=sample.kind,
        detail=position.title if position else (sample.role or ""),
        period=_period(sample.start, sample.end),
        url=position.url if position else None,
        links=sample.links,
        entries=tuple(sorted(entries, key=lambda entry: entry.rank)),
    )


def _period(start: str | None, end: str | None) -> str:
    """Format a date range the way the template expects: "2022–present"."""
    if start is None:
        return ""
    finish = "present" if end in (None, "present") else str(end)[:4]
    return f"{start[:4]}–{finish}"
