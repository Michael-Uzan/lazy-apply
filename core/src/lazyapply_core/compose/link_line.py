"""The projects that did not get an entry, named on one line.

A full entry costs a heading and two bullets; a name and its links cost a
fraction of one line. So after the entries are placed, every other project in
the ranking goes here, in rank order -- the profile's strongest work is visible
even when the page has no room to describe it.

Every name and URL comes from evidence front matter through ``position_plan``,
the route a project heading's facts already take, and the model writes none of
it. That is the point of the line being separate from the entries: it adds no
claim anyone has to check.

``fit_link_line`` renders without ``render_to_fit``. That loop's answer to a
page that overflows is to drop bullets, and dropping experience to make room
for a line of extras is the one trade this feature refuses. Here an overflow
means a shorter line, and a line too long to fit at one name means no line.
"""

from __future__ import annotations

from collections.abc import Collection

from lazyapply_core.compose import layout
from lazyapply_core.compose.plan import position_plan
from lazyapply_core.compose.render.loop import FitResult, render_as_is
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.config import MAX_LINK_PROJECTS
from lazyapply_core.domain import CvContent, CvEntry, Evidence, EvidenceKind, Profile, SelectionPlan

BUDGET = layout.BUDGET["project_links"]


def link_entries(
    plan: SelectionPlan,
    *,
    shown: Collection[str],
    profile: Profile,
    evidence: tuple[Evidence, ...],
    limit: int = MAX_LINK_PROJECTS,
) -> tuple[CvEntry, ...]:
    """The projects missing from the page, best fit first, at most ``limit``.

    ``shown`` is the labels of the project entries that are *on the page*, not
    the ones in the plan. The difference matters: the trim loop removes a whole
    project with its last bullet, so a project can be in the plan and absent
    from the page. Excluding it here would make a trimmed project vanish
    without a trace, which is the one case this line exists for.

    A project with any link the header already carries is left out: the reader
    reaches it from the top of the page, and the line is the scarcest room.

    Candidates are the ranking first, then any other project the plan carried.
    Ids with no evidence are skipped.
    """
    by_id = {block.evidence_id: block for block in evidence}
    have_evidence = {block.position_id for block in evidence if block.kind is EvidenceKind.PROJECT}
    planned = [p.position_id for p in plan.positions if p.kind is EvidenceKind.PROJECT]
    header_urls = {str(link.url) for link in profile.links}
    entries: list[CvEntry] = []
    seen: set[str] = set()
    for position_id in (*plan.project_order, *planned):
        if position_id in seen or position_id not in have_evidence:
            continue
        seen.add(position_id)
        position = position_plan(position_id, [], by_id=by_id, profile=profile)
        if position.label in shown or any(str(link.url) in header_urls for link in position.links):
            continue
        entries.append(CvEntry(label=position.label, period="", detail="", links=position.links))

    return tuple(entries[:limit])


def reserve_link_line(
    profile: Profile, content: CvContent, candidates: tuple[CvEntry, ...]
) -> CvContent:
    """``content`` carrying the widest prefix of ``candidates`` that fits its row.

    Called before the trim loop. On a full page the line cannot be added
    afterwards, and the loop would remove a whole project without a trace; with
    the line already in place, the loop drops a bullet to make room for it.
    Measures the line alone, so a page that overflows still gets an answer.
    Returns ``content`` unchanged when there are no candidates or none fits.
    """
    for count in range(len(candidates), 0, -1):
        reserved = content.model_copy(update={"more_projects": candidates[:count]})
        if _line_height(render_as_is(profile, reserved).rendered) in range(1, BUDGET + 1):
            return reserved

    return content


def fit_link_line(previous: FitResult, candidates: tuple[CvEntry, ...]) -> FitResult:
    """``previous`` with the longest prefix of ``candidates`` that fits.

    Renders the whole line, then one name fewer, until the page has no layout
    violation at all. The line already on ``previous`` (a reservation made
    before the trim) is replaced, never kept: when not even the first name fits
    the result is ``previous`` without a line. The tail is what goes: the
    ranking put the best-fitting first.

    Renders with ``previous.profile``, so a hobbies line the loop removed to fit
    stays removed.
    """
    for count in range(len(candidates), 0, -1):
        content = previous.content.model_copy(update={"more_projects": candidates[:count]})
        attempt = render_as_is(previous.profile, content, trims=previous.trims)
        if not attempt.violations and _line_height(attempt.rendered) <= BUDGET:
            return attempt

    if not previous.content.more_projects:
        return previous

    bare = previous.content.model_copy(update={"more_projects": ()})

    return render_as_is(previous.profile, bare, trims=previous.trims)


def _line_height(rendered: RenderedCv) -> int:
    """Lines the link line occupies; 0 if it is absent."""
    boxes = [box for box in rendered.boxes if box.budget == "project_links"]
    return max((layout.lines_for(box.height_pt) for box in boxes), default=0)
