"""The page's own limit on bullets, and who it may not cut.

The per-position taper in ``quota.py`` reasons about one position at a time, so
it cannot keep the page: 4+3+2+1+1+1 is a legal set of ceilings that sums to an
illegal page once a project adds its two. This module takes bullets away until
the sum fits, weakest rank first.

Weakest-rank-first alone cut the wrong things. On a posting whose headline
theme was only a nice-to-have ("AI agents"), the current employer's two best
lines were rank 2, while six old projects held rank 0 because they happened to
match generic must-haves, so the ceiling left the current job with one line and
kept three tutorial projects. The newest job therefore has a floor
(``NEWEST_JOB_FLOOR``) the ceiling cannot cut below; the projects, which can
fall back to the one-line link list, pay instead.
"""

from __future__ import annotations

from lazyapply_core.domain import EvidenceKind, PlanEntry, PositionPlan

MAX_TOTAL_BULLETS = 12
"""The most bullets the page holds, across every section.

Measured with a Projects section present: 12 renders one page at seven
positions, 14 renders two. The taper cannot enforce this on its own, because
it reasons about one position at a time -- 4+3+2+1+1+1 is a legal set of
ceilings that sums to an illegal page once a project adds its two.

Flat rather than a function of position count, because it only ever binds at
six or seven positions: a four-job CV's taper sums to 10 and a two-job CV's
to 7. ``compose.cutoff`` keeps a CV to ``MAX_POSITIONS`` jobs before this runs,
so seven is the most employment positions it ever sees. It is still a floor
the trim loop may have to improve on, which is what the trim loop is for.
"""


MAX_MATCHED_PROJECTS = 2
"""Projects a posting's requirements may put on the page with their own bullets.

Each matched project costs a heading and a line, and the coverage rule then
protects its line from the trim loop because it is the sole showing of some
must-have -- so six one-line tutorial projects filled the page and pushed the
current job down to one line. Three was tried and still cost the second and
third jobs their own second and third lines on a real posting, so two: the
page then holds the newest jobs at depth, and two matches
``MIN_PROJECTS``. The rest are not discarded: leaving the plan makes them unplanned,
so the ranker offers them to the project floor and the link line.
"""

NEWEST_JOB_FLOOR = 3
"""Lines the newest job keeps however the page is crowded.

Three because the taper gives the newest job four, and a floor of four would
make the ceiling unable to bind on a CV with one long-tenured job. Never more
than the job has: the floor protects what was matched, it does not pad.
"""


def cap_projects(positions: tuple[PositionPlan, ...]) -> tuple[PositionPlan, ...]:
    """``positions`` with at most ``MAX_MATCHED_PROJECTS`` projects.

    Kept by best rank first (the lowest rank on any of its entries), then the
    newest period, then the order they came in. An undated project sorts as the
    oldest. Jobs are never cut, and the survivors keep their place.
    """
    projects = [position for position in positions if position.kind is EvidenceKind.PROJECT]
    ranked = sorted(
        projects,
        key=lambda position: (
            min((entry.rank for entry in position.entries), default=0),
            _newest_first(position.period),
        ),
    )
    keep = {position.position_id for position in ranked[:MAX_MATCHED_PROJECTS]}

    return tuple(
        position
        for position in positions
        if position.kind is not EvidenceKind.PROJECT or position.position_id in keep
    )


def _newest_first(period: str) -> tuple[int, ...]:
    """A sort key that puts the later period first; a missing one last."""
    return tuple(-ord(char) for char in period) or (1,)


def fit_total(
    kept: dict[str, tuple[PlanEntry, ...]],
    positions: tuple[PositionPlan, ...],
    limits: dict[str, int],
) -> None:
    """Drop bullets until the page's own ceiling is met. Mutates ``kept``.

    The weakest rank goes first, and the oldest position breaks a tie: a
    nice-to-have under a job from 2014 leaves before a must-have under the
    current one. The newest job never goes below ``NEWEST_JOB_FLOOR``.

    No position is ever emptied. A heading with nothing under it still
    renders, and a thin heading is better than a dangling one -- so if every
    position is down to its floor and the total is still over, this returns
    and the trim loop deals with what is left. That is also why the loop
    cannot spin: every pass either removes a bullet or breaks.

    ``limits`` is only read to find the newest job: the one holding the
    largest employment ceiling, which ``quota`` gives to the newest.
    """
    floors = _floors(positions, limits)
    # Negated in the sort key below: ``max`` must prefer the *smallest* of
    # these, and 0 is the oldest position.
    rank_of = {
        position.position_id: index
        for index, position in enumerate(sorted(positions, key=lambda position: position.period))
    }

    while sum(len(entries) for entries in kept.values()) > MAX_TOTAL_BULLETS:
        droppable = [
            (entries[-1].rank, -rank_of[position_id], position_id)
            for position_id, entries in kept.items()
            if len(entries) > floors[position_id]
        ]
        if not droppable:
            return
        _, _, position_id = max(droppable)
        kept[position_id] = kept[position_id][:-1]


def _floors(positions: tuple[PositionPlan, ...], limits: dict[str, int]) -> dict[str, int]:
    """Each position's least line count: one, or the floor for the newest job."""
    floors = {position.position_id: 1 for position in positions}
    jobs = [position for position in positions if position.kind is EvidenceKind.EMPLOYMENT]
    if jobs:
        newest = max(jobs, key=lambda position: (position.period, limits[position.position_id]))
        floors[newest.position_id] = NEWEST_JOB_FLOOR

    return floors
