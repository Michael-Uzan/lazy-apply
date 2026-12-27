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

A project that loses its last line moves to the link line rather than off the
page. It used to be deleted, on the reasoning that ``compose.link_line``
would name it afterwards -- but that line is reserved before the trim, from the
projects not on the page *then*, so a project the trim removed had no row
reserved, and on the full page the trim leaves behind no row could be added.
A real CV lost a project entirely that way. Moving it here puts the line on the
page while the loop is still measuring, so the loop pays for it with a bullet.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping

from lazyapply_core.compose.ceiling import NEWEST_JOB_FLOOR
from lazyapply_core.compose.floor import FILL_RANK
from lazyapply_core.domain import CvBullet, CvContent, CvEntry

TRIM_LIMIT = 5
"""How many bullets may be dropped before the attempt is abandoned.

A bound rather than a retry budget. Needing six drops means the content was
far too long to begin with, and silently returning a one-bullet CV would hide
that.
"""


def trim_once(
    content: CvContent,
    covers: Mapping[str, frozenset[str]] | None = None,
    *,
    linked: Collection[str] = frozenset(),
    keep: Collection[str] = frozenset(),
) -> CvContent | None:
    """Remove the single least important bullet.

    Args:
        content: the page.
        covers: the must-haves each line shows, by its text. A line holding
            the only showing of one stays.
        linked: the URLs the header carries. A removed project with one of
            them is not named on the link line, as in ``link_entries``.
        keep: texts of bullets that may not be removed, however weak. A
            revision that has just put a project on the page passes its lines
            here: they carry ``FILL_RANK``, so without this they would be the
            first thing the loop trims.

    Returns:
        The content with one bullet gone, or ``None`` when there are no
        bullet can be dropped.
    """
    victim = _weakest(content, covers or {}, keep)
    if victim is None:
        return None

    emptied = tuple(
        _named(entry)
        for entry in content.projects
        if len(entry.bullets) == 1 and entry.bullets[0] is victim
        if not any(str(link.url) in linked for link in entry.links)
    )

    return content.model_copy(
        update={
            "experience": _without(content.experience, victim),
            "projects": _without(content.projects, victim),
            "more_projects": (*emptied, *content.more_projects),
        }
    )


def trim_extra(
    content: CvContent,
    *,
    linked: Collection[str] = frozenset(),
    keep: Collection[str] = frozenset(),
) -> CvContent | None:
    """Remove one bullet of a project the floor or the fill added, if any.

    ``None`` when the weakest bullet is anything else: this never cuts what the
    plan asked for. It is separate from ``trim_once`` so the loop can spend
    these first, and without counting them against ``TRIM_LIMIT``.
    """
    victim = _weakest(content, {}, keep)
    if victim is None or victim.rank != FILL_RANK:
        return None

    return trim_once(content, linked=linked, keep=keep)


def _named(entry: CvEntry) -> CvEntry:
    """A project as the link line names it: its name and links, nothing more.

    First on the line, because it ranked above everything already there --
    that is why it had an entry.
    """
    return CvEntry(label=entry.label, period="", detail="", links=entry.links)


def _weakest(
    content: CvContent, covers: Mapping[str, frozenset[str]], keep: Collection[str]
) -> CvBullet | None:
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
        spare = _spare(content, covers, newest_floor, keep)
        if spare:
            return _oldest_of_the_weakest(spare)

    return None


def _spare(
    content: CvContent,
    covers: Mapping[str, frozenset[str]],
    newest_floor: int,
    keep: Collection[str],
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
        if bullet.text not in keep
        and all(shown[musthave] > 1 for musthave in covers.get(bullet.text, ()))
    ]


def _oldest_of_the_weakest(spare: list[tuple[str, CvBullet]]) -> CvBullet:
    worst = max(bullet.rank for _, bullet in spare)
    weakest = [(period, bullet) for period, bullet in spare if bullet.rank == worst]
    oldest = min(period for period, _ in weakest)

    return [bullet for period, bullet in weakest if period == oldest][-1]


def _without(entries: tuple[CvEntry, ...], victim: CvBullet) -> tuple[CvEntry, ...]:
    """Drop ``victim`` and any entry it leaves empty.

    A project heading with no bullets under it is a formatting bug, not a CV
    entry, so the heading goes with its last bullet and ``trim_once`` names
    the project on the link line instead. ``_weakest`` never picks a job's
    last one.
    """
    kept: list[CvEntry] = []
    for entry in entries:
        bullets = tuple(bullet for bullet in entry.bullets if bullet is not victim)
        if bullets:
            kept.append(entry.model_copy(update={"bullets": bullets}))
    return tuple(kept)
