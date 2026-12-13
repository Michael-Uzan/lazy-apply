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

from dataclasses import replace

from lazyapply_core.compose import layout
from lazyapply_core.compose.floor import unplanned_projects
from lazyapply_core.compose.plan import position_plan
from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.compose.render.loop import FitResult, expected_urls, pdf_urls
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.compose.render.weasy import render_pdf
from lazyapply_core.compose.verify.layout import verify_layout
from lazyapply_core.config import MAX_LINK_PROJECTS
from lazyapply_core.domain import CvEntry, Evidence, Profile, SelectionPlan


def link_entries(
    plan: SelectionPlan,
    *,
    profile: Profile,
    evidence: tuple[Evidence, ...],
    limit: int = MAX_LINK_PROJECTS,
) -> tuple[CvEntry, ...]:
    """The plan's unplanned projects, best fit first, at most ``limit``.

    A project that is already a position of the plan is not here: it has its
    own entry. Ids in ``project_order`` with no evidence are skipped.
    """
    by_id = {block.evidence_id: block for block in evidence}
    available = {digest.position_id for digest in unplanned_projects(plan, evidence)}
    entries: list[CvEntry] = []
    for position_id in plan.project_order:
        if position_id not in available:
            continue
        position = position_plan(position_id, [], by_id=by_id, profile=profile)
        entries.append(CvEntry(label=position.label, period="", detail="", links=position.links))

    return tuple(entries[:limit])


def fit_link_line(previous: FitResult, candidates: tuple[CvEntry, ...]) -> FitResult:
    """``previous`` with the longest prefix of ``candidates`` that fits.

    Renders the whole line, then one name fewer, until the page has no layout
    violation at all. Returns ``previous`` itself if not even the first name
    fits. The tail is what goes: the ranking put the best-fitting first.

    Renders with ``previous.profile``, so a hobbies line the loop removed to fit
    stays removed.
    """
    for count in range(len(candidates), 0, -1):
        content = previous.content.model_copy(update={"more_projects": candidates[:count]})
        html = assemble(previous.profile, content)
        rendered = render_pdf(html)
        violations = verify_layout(
            rendered, expected_urls(previous.profile, content), found_urls=pdf_urls(rendered)
        )
        if not violations and _line_height(rendered) <= layout.BUDGET["project_links"]:
            return replace(previous, rendered=rendered, content=content, html=html)

    return previous


def _line_height(rendered: RenderedCv) -> int:
    """Lines the link line occupies; 0 if it is absent."""
    boxes = [box for box in rendered.boxes if box.budget == "project_links"]
    return max((layout.lines_for(box.height_pt) for box in boxes), default=0)
