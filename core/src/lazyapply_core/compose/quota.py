"""How many bullets each position is allowed, and which ones lose.

Two rules, both pure, both applied to the plan *before* the composer runs:

- **One bullet per evidence block, per position.** Several requirements
  routinely select the same story -- the first real CV carried five
  restatements of one dashboard migration, each grounded and cited, because
  five requirements had chosen that block. Collapsing them is a selection
  fix, not a prose fix: no prompt can make two bullets written from identical
  evidence say different things.
- **A per-position ceiling that tapers by recency.** The newest job earns the
  most lines, the oldest earns one.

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
"""

from __future__ import annotations

from lazyapply_core.domain import EvidenceKind, PlanEntry, PositionPlan

BULLETS_BY_RECENCY = (4, 3, 2)
"""The ceiling for the newest, second and third position. Newest first.

Position within *this CV*, not absolute age: a two-job CV's older job is the
second position and keeps 3. That is deliberate -- the page has the room, and
what makes an old job look old is the newer jobs above it, which a two-job CV
has only one of.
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
built.
"""


def limit_for(index: int, kind: EvidenceKind) -> int:
    """How many bullets the position at ``index`` may keep, newest first."""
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
    by_recency = sorted(positions, key=lambda position: position.period, reverse=True)
    limits = {
        position.position_id: limit_for(index, position.kind)
        for index, position in enumerate(by_recency)
    }

    return tuple(
        position.model_copy(
            update={"entries": _kept(position.entries, limits[position.position_id])}
        )
        for position in positions
    )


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
