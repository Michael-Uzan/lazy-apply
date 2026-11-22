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

from lazyapply_core.domain import CvBullet, CvContent, CvEntry

TRIM_LIMIT = 5
"""How many bullets may be dropped before the attempt is abandoned.

A bound rather than a retry budget. Needing six drops means the content was
far too long to begin with, and silently returning a one-bullet CV would hide
that.
"""


def trim_once(content: CvContent) -> CvContent | None:
    """Remove the single least important bullet.

    Returns:
        The content with one bullet gone, or ``None`` when there are no
        bullets left to drop.
    """
    victim = _weakest(content)
    if victim is None:
        return None

    return content.model_copy(
        update={
            "experience": _without(content.experience, victim),
            "projects": _without(content.projects, victim),
        }
    )


def _weakest(content: CvContent) -> CvBullet | None:
    """The highest-ranked bullet, ties broken by document order.

    ``max`` keeps the first maximum it sees, so reversing makes it keep the
    last -- the later of two equally weak bullets. Deterministic either way;
    this way a tie drops from the bottom of the page, which reads better.
    """
    bullets = content.all_bullets
    if not bullets:
        return None
    return max(reversed(bullets), key=lambda bullet: bullet.rank)


def _without(entries: tuple[CvEntry, ...], victim: CvBullet) -> tuple[CvEntry, ...]:
    """Drop ``victim`` and any entry it leaves empty.

    An employer heading with no bullets under it is a formatting bug, not a
    CV entry, so the entry goes with its last bullet.
    """
    kept: list[CvEntry] = []
    for entry in entries:
        bullets = tuple(bullet for bullet in entry.bullets if bullet is not victim)
        if bullets:
            kept.append(entry.model_copy(update={"bullets": bullets}))
    return tuple(kept)
