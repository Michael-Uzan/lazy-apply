"""Which jobs make the page at all.

``history`` gives every unmatched job a line and ``quota`` never empties a
position, so a career of thirteen jobs printed thirteen headings and ran to two
pages. The quota was measured up to seven positions; nothing kept the count
there. This stage does, by removing whole jobs from the plan before the quota
ranks what is left.

A job is dropped when it is not among the newest ``MAX_POSITIONS``, or when it
ended more than ``MAX_YEARS_BACK`` years ago. A strong match does not save it:
an old job's best line is said better by a recent one, and an exception would
let the posting decide whether a twenty-year-old role is on the page.

It runs on the plan rather than on the profile. Filtering ``profile.positions``
first fails, because ``build_plan`` refuses employment evidence whose employer
is not in the profile, and a dropped job's evidence is still in the pack. It is
not inside ``build_plan`` either: that function is tested without a page rule
and without a clock, and ``now`` is a parameter here for the same reason.

Dates come from ``profile.json``, the verbatim source, not from the plan's
``period`` text.
"""

from __future__ import annotations

from lazyapply_core.config import MAX_POSITIONS, MAX_YEARS_BACK
from lazyapply_core.domain import (
    CutReason,
    EvidenceKind,
    Position,
    PositionCut,
    PositionPlan,
    Profile,
    RequirementKind,
    Role,
    SelectionPlan,
)
from lazyapply_core.ingest.slug import slugify

_PRESENT = "9999-12"
"""Sorts after every real month, so a current job is the newest."""


def apply_cutoff(
    plan: SelectionPlan,
    *,
    profile: Profile,
    role: Role,
    now: str,
    max_positions: int = MAX_POSITIONS,
    max_years_back: int = MAX_YEARS_BACK,
) -> SelectionPlan:
    """Remove the employment positions that are too many or too old.

    Args:
        now: ``YYYY-MM``. Injected so the result is reproducible.

    Guarantees: projects are untouched; the newest job is always kept; a cut
    only ever takes jobs from the old end of the newest-first order, so it can
    never leave a gap; kept positions keep the order they came in. A plan with
    nothing to cut comes back equal to the one passed in.
    """
    dates = {slugify(position.company): position for position in profile.positions}
    jobs = sorted(
        (position for position in plan.positions if position.kind is EvidenceKind.EMPLOYMENT),
        key=lambda job: _newest_first_key(dates, job),
        reverse=True,
    )

    # Both conditions only get truer further down this order, so what is cut
    # is always a run from the old end.
    reasons: dict[str, CutReason] = {}
    for index, job in enumerate(jobs):
        if index == 0:
            continue
        if _months(now) - _months(_end(dates, job)) > max_years_back * 12:
            reasons[job.position_id] = CutReason.TOO_OLD
        elif index >= max_positions:
            reasons[job.position_id] = CutReason.TOO_MANY

    if not reasons:
        return plan

    kept = tuple(p for p in plan.positions if p.position_id not in reasons)
    carried = {entry.requirement_id for position in kept for entry in position.entries}
    must_haves = {r.id for r in role.requirements if r.kind is RequirementKind.MUST_HAVE}
    cuts = tuple(
        PositionCut(
            position_id=job.position_id,
            label=job.label,
            period=job.period,
            reason=reasons[job.position_id],
            lost_must_haves=tuple(
                sorted(
                    {entry.requirement_id for entry in job.entries} & must_haves - carried,
                )
            ),
        )
        for job in jobs
        if job.position_id in reasons
    )

    return plan.model_copy(update={"positions": kept, "cut": cuts})


def _end(dates: dict[str, Position], job: PositionPlan) -> str:
    """A job's end month, with "present" read as the latest of all."""
    end = dates[job.position_id].end
    return _PRESENT if end == "present" else end


def _newest_first_key(dates: dict[str, Position], job: PositionPlan) -> tuple[str, str]:
    """End month, then start month: two jobs ending together order by start."""
    return _end(dates, job), dates[job.position_id].start


def _months(year_month: str) -> int:
    year, month = year_month.split("-")
    return int(year) * 12 + int(month)
