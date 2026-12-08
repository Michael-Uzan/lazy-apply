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
    """The highest-ranked bullet that can go, ties broken by document order.

    A job's last line cannot: dropping it removes the job, and the reader sees
    a gap. A project's can.

    ``max`` keeps the first maximum it sees, so reversing makes it keep the
    last -- the later of two equally weak bullets. Deterministic either way;
    this way a tie drops from the bottom of the page, which reads better.
    """
    spare = [
        *(b for entry in content.experience if len(entry.bullets) > 1 for b in entry.bullets),
        *(b for entry in content.projects for b in entry.bullets),
    ]
    shown = Counter(m for b in content.all_bullets for m in covers.get(b.text, ()))
    spare = [b for b in spare if all(shown[m] > 1 for m in covers.get(b.text, ()))]
    if not spare:
        return None

    return max(reversed(spare), key=lambda bullet: bullet.rank)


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
