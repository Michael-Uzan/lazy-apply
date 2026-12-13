"""FitReport -> SelectionPlan.

The CV's entire shape is decided here, by pure code, before the composer runs.
Three rules:

- A requirement the model scored NONE is excluded. There is no evidence behind
  it, so there is nothing honest to write. A job left with nothing still
  appears, with one line -- see ``compose.history``.
- Entries are grouped by the position their evidence belongs to, because a CV
  is organised by employer, not by requirement.
- Every entry carries a rank, so the trim loop can drop the weakest content
  without asking anything to be rewritten.

Note what is *not* here: how many bullets each position keeps. That is
``quota.py``, applied by the graph's ``select`` node on this function's
output. Grouping and hard facts are one job; how much of a job to write about
is another, and keeping them apart is what lets this module's tests say
"this requirement is cited from two positions" without a page budget
silently deciding otherwise.
"""

from __future__ import annotations

from lazyapply_core.compose.history import history_entries
from lazyapply_core.domain import (
    Evidence,
    EvidenceKind,
    FitReport,
    MatchStatus,
    PlanEntry,
    Position,
    PositionPlan,
    Profile,
    RequirementKind,
    Role,
    SelectionPlan,
)
from lazyapply_core.ingest.slug import slugify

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
    opening: str = "",
) -> SelectionPlan:
    """Decide what the composer will be asked to write.

    ``opening`` is what code has already written of the summary, if anything.
    """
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

    grouped.update(history_entries(grouped, profile=profile, evidence=evidence))

    positions = tuple(
        position_plan(position_id, entries, by_id=by_id, profile=profile)
        for position_id, entries in grouped.items()
    )

    return SelectionPlan(
        role_id=report.role_id,
        profile_version=report.profile_version,
        positions=positions,
        summary_opening=opening,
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


def position_plan(
    position_id: str,
    entries: list[PlanEntry],
    *,
    by_id: dict[str, Evidence],
    profile: Profile,
) -> PositionPlan:
    """One CV heading, with its hard facts sourced as strictly as possible.

    ``label``, ``period``, ``detail`` and ``url`` are the employer's name,
    dates and job title -- the four fields ``docs/phase-2-design.md`` marks
    verbatim from ``profile.json``, and the four slice 7 will compare byte for
    byte. They used to be read off ``sample``: an arbitrary evidence block,
    picked by ``next()`` over dict order, whose front matter repeats the
    company and dates for the embedder's benefit with nothing checking that
    repetition. A CV could therefore print the front matter's spelling of an
    employer, and the hard-fact check would then be comparing code's output
    against a second unverified copy rather than against the profile.

    ``sample`` still supplies ``kind`` and ``links``, which are properties of
    the evidence rather than of a position, and it supplies everything for a
    PROJECT -- a project has no ``Profile.position`` by design, so its name,
    dates and links exist only in front matter.

    The PROJECT branch is tested *first*, and the profile lookup happens
    inside the employment branch rather than above the ``if``, so "a project
    has no profile position" is enforced by the control flow instead of merely
    asserted in this docstring. Checking ``position is not None`` first let a
    project whose name slugs to the same string as some company inherit that
    position's label, title, dates and url: "Lazy-Apply" in profile.json and
    "Lazy Apply" in front matter both slug to ``lazy-apply``, which is enough
    to print a wrong job title and a wrong URL on a project heading -- and the
    URL then reads as a LINK_MISMATCH, since the Projects block renders
    ``entry.links`` and never ``entry.url``.
    """
    sample = next(ev for ev in by_id.values() if ev.position_id == position_id)

    if sample.kind is EvidenceKind.PROJECT:
        label, detail = sample.context or position_id, sample.tagline or ""
        period, url = sample.year or _period(sample.start, sample.end), None
    elif (position := _position_for(position_id, profile)) is not None:
        label, detail = position.company, position.title
        period, url = _period(position.start, position.end), position.url
    else:
        raise ValueError(
            f"no profile position matches employment evidence for {position_id!r} "
            f"(front matter says {sample.company!r}); add it to profile.json or "
            f"re-ingest the evidence, because every hard fact on that CV heading "
            f"would otherwise come from unverified front matter"
        )

    return PositionPlan(
        position_id=position_id,
        label=label,
        kind=sample.kind,
        detail=detail,
        period=period,
        ai=sample.ai.label if sample.ai and sample.kind is EvidenceKind.PROJECT else "",
        url=url,
        links=sample.links,
        entries=tuple(sorted(entries, key=lambda entry: entry.rank)),
    )


def _position_for(position_id: str, profile: Profile) -> Position | None:
    """The profile position this group of evidence belongs to.

    Joined on the slug, not on ``company ==``, because the slug is already the
    key the plan groups by: ``Evidence.position_id`` is ``slugify(company)``,
    assigned by the parser. An exact string join is a second, stricter notion
    of identity living beside the first, and it fails open -- "Northwind
    trading" in front matter would silently stop matching "Northwind Trading"
    in the profile while still grouping under the same heading.
    """
    return next((p for p in profile.positions if slugify(p.company) == position_id), None)


def _period(start: str | None, end: str | None) -> str:
    """Format a date range the way the reference CV writes it: "2022 - present".

    A spaced ASCII hyphen, not an en dash. The typographically correct glyph
    for a range is "–", and that is what shipped; the reference CV uses "-"
    with spaces around it, and matching the document someone actually sends
    beats being right about punctuation.
    """
    if start is None:
        return ""
    finish = "present" if end in (None, "present") else str(end)[:4]
    return f"{start[:4]} - {finish}"
