"""Making a CV fit one page by removing content, not by rewriting it.

The obvious approach -- tell the model to be more concise and render again --
is a loop with no convergence guarantee that spends tokens on every pass. This
one spends nothing and always terminates.

The model emits more bullets than will fit. Each carries the rank its
requirement earned in the FitReport:

    must-have + STRONG      rank 0   kept longest
    must-have + PARTIAL     rank 1
    nice-to-have + STRONG   rank 2
    nice-to-have + PARTIAL  rank 3   dropped first

Code drops from the bottom. What survives is exactly the evidence that
justifies the verdict.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from lazyapply_core.compose.ceiling import NEWEST_JOB_FLOOR
from lazyapply_core.domain import CvBullet, CvContent, CvEntry

TRIM_LIMIT = 5
"""How many bullets may be dropped before the attempt is abandoned.

A bound rather than a retry budget. Needing six drops means the content was
far too long to begin with, and silently returning a one-bullet CV would hide
that.
"""


def trim_once(
    content: CvContent, covers: Mapping[str, frozenset[str]] | None = None
) -> CvContent | None:
    """Remove the single least important bullet.

    Args:
        content: the page.
        covers: the must-haves each line shows, by its text. A line holding
            the only showing of one stays.

    Returns:
        The content with one bullet gone, or ``None`` when there are no
        bullet can be dropped.
    """
    victim = _weakest(content, covers or {})
    if victim is None:
        return None

    return content.model_copy(
        update={
            "experience": _without(content.experience, victim),
            "projects": _without(content.projects, victim),
        }
    )


def _weakest(content: CvContent, covers: Mapping[str, frozenset[str]]) -> CvBullet | None:
    """The highest-ranked bullet that can go; among equals, the oldest entry's.

    A job's last line cannot: dropping it removes the job, and the reader sees
    a gap. A project's can.

    The newest job's first ``NEWEST_JOB_FLOOR`` lines go last, as they do in
    ``compose.ceiling``: this loop runs on the rendered page and would
    otherwise cut by rank what the plan was careful to keep. "Last" and not
    "never" -- a page that cannot fit any other way must still shrink, so the
    protection is tried first and given up only when nothing else can go. The
    newest job is the first entry because ``compose.content`` sorts newest
    first.

    Age breaks a rank tie because equal rank means equal importance to the
    posting, and then the older line says less about current ability. It reads
    the entry's ``period``, which sorts correctly as text ("2026" after
    "2021", "2025 - present" after "2024 - 2025") and sorts an undated entry
    first, so a project nobody dated is treated as the oldest. Breaking the
    tie by document order alone only worked while the page happened to be
    sorted newest-first. Document order still settles a tie in age: the later
    of two equally old, equally weak bullets goes, which reads better.
    """
    for newest_floor in (NEWEST_JOB_FLOOR, 1):
        spare = _spare(content, covers, newest_floor)
        if spare:
            return _oldest_of_the_weakest(spare)

    return None


def _spare(
    content: CvContent, covers: Mapping[str, frozenset[str]], newest_floor: int
) -> list[tuple[str, CvBullet]]:
    """Bullets that may go, each with its entry's period."""
    spare = [
        *(
            (entry.period, bullet)
            for index, entry in enumerate(content.experience)
            if len(entry.bullets) > (newest_floor if index == 0 else 1)
            for bullet in entry.bullets
        ),
        *((entry.period, bullet) for entry in content.projects for bullet in entry.bullets),
    ]
    shown = Counter(
        musthave for bullet in content.all_bullets for musthave in covers.get(bullet.text, ())
    )

    return [
        (period, bullet)
        for period, bullet in spare
        if all(shown[musthave] > 1 for musthave in covers.get(bullet.text, ()))
    ]


def _oldest_of_the_weakest(spare: list[tuple[str, CvBullet]]) -> CvBullet:
    worst = max(bullet.rank for _, bullet in spare)
    weakest = [(period, bullet) for period, bullet in spare if bullet.rank == worst]
    oldest = min(period for period, _ in weakest)

    return [bullet for period, bullet in weakest if period == oldest][-1]


def _without(entries: tuple[CvEntry, ...], victim: CvBullet) -> tuple[CvEntry, ...]:
    """Drop ``victim`` and any entry it leaves empty.

    A project heading with no bullets under it is a formatting bug, not a CV
    entry, so the project goes with its last bullet. ``_weakest`` never picks a
    job's last one.
    """
    kept: list[CvEntry] = []
    for entry in entries:
        bullets = tuple(bullet for bullet in entry.bullets if bullet is not victim)
        if bullets:
            kept.append(entry.model_copy(update={"bullets": bullets}))
    return tuple(kept)
