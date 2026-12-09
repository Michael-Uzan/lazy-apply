"""How many bullets each position is allowed, and which ones lose.

Two rules, both pure, both applied to the plan *before* the composer runs:

- **One bullet per evidence block, per position.** Several requirements
  routinely select the same story -- the first real CV carried five
  restatements of one dashboard migration, each grounded and cited, because
  five requirements had chosen that block. Collapsing them is a selection
  fix, not a prose fix: no prompt can make two bullets written from identical
  evidence say different things.
- **A per-position ceiling that tapers by recency, within its own section.**
  The newest job earns the most lines, the oldest earns one. A project
  queues with projects, not with jobs: the page has an Experience section and
  a Projects section, so "newest position" only means anything inside one of
  them.
- **A ceiling on the whole page.** The taper alone cannot keep it -- six jobs
  and a project sum to 14 where the page holds 12.

Running before the composer rather than after is the expensive half of the
decision. The trim loop can already drop a bullet that will not fit, but it
runs on rendered output -- after the model has been paid to write it. The
first real CV wrote 12 bullets for a page that holds 7 at that shape, so 40%
of the composition spend was bought and discarded. Count is the one thing
knowable before rendering; length is not, which is why the trim loop stays.

The numbers are measured, not chosen. Rendering uniform two-line bullets
against this stylesheet:

    2 positions:  8 each fits  (16 total)
    3 positions:  6 each fits  (18 total)
    4 positions:  4 each fits  (16 total)
    6 positions:  2 each fits  (12 total)
    7 positions:  1 each fits  ( 7 total)

Capacity falls as positions rise, because each heading costs its own line and
its own block spacing -- so a flat cap is wrong in both directions at once: 6
per position fits three jobs and overflows six, while 2 per position fits six
jobs and wastes half the page on two. ``4, 3, 2, 1, 1, ...`` sums to 12 on a
six-job CV, which renders one page, and to 7 on a two-job CV, which leaves
room the trim loop never has to reclaim. ``5, 4, 3, 2, 1, 1`` was measured
too, at 16, and takes two pages.

With a Projects section the capacity falls again, because that section costs
a heading of its own:

    7 positions (6 jobs + a project):  12 bullets fits, 14 does not
    6 positions (5 jobs + a project):  13 fits

Hence ``MAX_TOTAL_BULLETS``. It binds only where the taper overshoots -- a
two-job CV with a project sums to 9 and is never touched by it.
"""

from __future__ import annotations

from lazyapply_core.domain import EvidenceKind, PlanEntry, PositionPlan

BULLETS_BY_RECENCY = (4, 3, 2)
"""The ceiling for the newest, second and third position of a section.

Position within *this CV's section*, not absolute age, and two things follow
from that. A two-job CV's older job is the second position and keeps 3: the
page has the room, and what makes an old job look old is the newer jobs above
it, which a two-job CV has only one of. And a project never consumes a job's
slot -- ranking all positions together let a 2026 project take the newest
slot and push a two-job CV's current employer down to 3 bullets on a page
with room for 8.
"""

OLDEST_BULLETS = 1
"""The ceiling for every position older than the third.

One line, not two: a job from eight years ago is on the page to show the
career is continuous, and anything it says about current ability is said
better by a recent job.
"""

PROJECT_BULLETS = 2
"""A project's ceiling, whatever its date.

Exactly the two lines the layout names: ``BUDGET["project_what"]`` and
``BUDGET["project_how"]``. A project is not on the page for its recency, so
tapering it would let its date decide whether it gets to say how it was
built. Every project gets the same two, which is right while a CV carries
one; a CV with three projects spends six bullets on them and wants a budget
for the section rather than per project.
"""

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


def limit_for(index: int, kind: EvidenceKind) -> int:
    """How many bullets a position may keep.

    Args:
        index: Its place among the positions of its own kind, newest first.
            Employment and projects are separate queues, because they are
            separate sections on the page.
    """
    if kind is EvidenceKind.PROJECT:
        return PROJECT_BULLETS
    if index < len(BULLETS_BY_RECENCY):
        return BULLETS_BY_RECENCY[index]
    return OLDEST_BULLETS


def apply_quota(positions: tuple[PositionPlan, ...]) -> tuple[PositionPlan, ...]:
    """Deduplicate each position's evidence, then cut it to its ceiling.

    Dedupe first, and the order is load-bearing: five entries on one block
    plus three on their own collapse to 1 + 3, which is inside every ceiling
    here, where truncating first would keep five near-identical lines and
    discard the three that had something to add.

    Returns the positions in the order they came in. Recency decides each
    position's *ceiling*, not where it appears -- ``compose.content`` sorts
    the page, and reordering here would give two modules an opinion about it.
    """
    limits = _limits(positions)
    kept = {
        position.position_id: _kept(position.entries, limits[position.position_id])
        for position in positions
    }
    _fit_total(kept, _oldest_first(positions))

    return tuple(
        position.model_copy(update={"entries": kept[position.position_id]})
        for position in positions
    )


def _limits(positions: tuple[PositionPlan, ...]) -> dict[str, int]:
    """Each position's ceiling, ranked newest-first inside its own section."""
    limits: dict[str, int] = {}
    for kind in (EvidenceKind.EMPLOYMENT, EvidenceKind.PROJECT):
        section = sorted(
            (position for position in positions if position.kind is kind),
            key=lambda position: position.period,
            reverse=True,
        )
        for index, position in enumerate(section):
            limits[position.position_id] = limit_for(index, position.kind)
    return limits


def _oldest_first(positions: tuple[PositionPlan, ...]) -> list[str]:
    """Position ids, oldest first -- the order the total ceiling takes from."""
    return [
        position.position_id for position in sorted(positions, key=lambda position: position.period)
    ]


def _fit_total(kept: dict[str, tuple[PlanEntry, ...]], oldest_first: list[str]) -> None:
    """Drop bullets until the page's own ceiling is met. Mutates ``kept``.

    The weakest rank goes first, and the oldest position breaks a tie: a
    nice-to-have under a job from 2014 leaves before a must-have under the
    current one.

    No position is ever emptied. A heading with nothing under it still
    renders, and a thin heading is better than a dangling one -- so if every
    position is down to its last bullet and the total is still over, this
    returns and the trim loop deals with what is left. That is also why the
    loop cannot spin: every pass either removes a bullet or breaks.
    """
    # Negated in the sort key below: ``max`` must prefer the *smallest* of
    # these, and 0 is the oldest position.
    rank_of = {position_id: index for index, position_id in enumerate(oldest_first)}

    while sum(len(entries) for entries in kept.values()) > MAX_TOTAL_BULLETS:
        droppable = [
            (entries[-1].rank, -rank_of[position_id], position_id)
            for position_id, entries in kept.items()
            if len(entries) > 1
        ]
        if not droppable:
            return
        _, _, position_id = max(droppable)
        kept[position_id] = kept[position_id][:-1]


def _kept(entries: tuple[PlanEntry, ...], limit: int) -> tuple[PlanEntry, ...]:
    """The entries worth writing, best-ranked first, at most ``limit`` of them.

    An entry survives deduplication if it cites at least one block no
    better-ranked entry has claimed. "At least one" rather than "none
    already seen": a bullet drawing on a written-about block *and* a fresh one
    has something new to say, and dropping it would lose the fresh block
    entirely.
    """
    kept: list[PlanEntry] = []
    claimed: set[str] = set()

    for entry in sorted(entries, key=lambda entry: entry.rank):
        if claimed.issuperset(entry.evidence_ids):
            continue
        kept.append(entry)
        claimed.update(entry.evidence_ids)
        if len(kept) == limit:
            break

    return tuple(kept)
