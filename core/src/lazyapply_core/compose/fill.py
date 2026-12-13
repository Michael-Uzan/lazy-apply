"""Spending spare room on projects, measured by the renderer.

The quota and the floor decide before anything is rendered, and the only thing
that knows how much room is left is a rendered page. So this runs after the page
fits: it takes the best-ranked project not yet on the page, writes it, and keeps
it only if the page is *exactly as good with it* -- one page, no layout
violation, the hobbies line still there, and every line it wrote grounded. The
first project that fails stops the fill, so a small project further down cannot
jump a larger one that did not fit.

It adds to the page it was given rather than rebuilding from the plan. The trim
loop has already removed bullets, and a rebuild would bring every one back.

It cannot use ``render_to_fit``: that loop answers an overflow by dropping the
hobbies line and then bullets, which is the right trade for content the plan
asked for and the wrong one for extras. Here an overflow means "not this one".

A new project's bullets are verified here, because the graph's verify node ran
before they existed and nothing after it would look. There is no repair round:
a project that cannot be grounded on the first try is simply not added, which
costs one call.

What it does not do is rewrite the summary. The summary was written from the
bullets that existed, so it promises nothing the added projects show.
"""

from __future__ import annotations

from dataclasses import dataclass

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.cache import BulletCache
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.floor import promote
from lazyapply_core.compose.keys import position_key
from lazyapply_core.compose.link_line import fit_link_line, link_entries
from lazyapply_core.compose.render.loop import FitResult, render_as_is
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.compose.verify.content import verify_content
from lazyapply_core.compose.vocab import build_vocabulary
from lazyapply_core.config import MAX_ADDED_PROJECTS
from lazyapply_core.domain import Evidence, Profile, Role, SelectionPlan


@dataclass(frozen=True)
class FillResult:
    fit: FitResult
    plan: SelectionPlan
    bullets: dict[str, PositionBullets]
    added: tuple[str, ...]
    """Position ids of the projects that were added, in the order they were."""


def fill_projects(
    *,
    previous: FitResult,
    plan: SelectionPlan,
    bullets: dict[str, PositionBullets],
    summary: str,
    role: Role,
    profile: Profile,
    evidence: dict[str, Evidence],
    composer: Composer,
    cache: BulletCache | None,
    model_id: str,
    limit: int = MAX_ADDED_PROJECTS,
) -> FillResult:
    """``previous`` with as many ranked projects as fit, then the link line.

    Guarantees the returned page has no layout violation if ``previous`` had
    none, loses nothing ``previous`` showed, and is ``previous`` itself when
    nothing could be added.
    """
    everything = tuple(evidence.values())
    vocabulary = build_vocabulary(evidence=everything, profile=profile, role=role)
    current, current_plan, written = previous, plan, dict(bullets)
    added: list[str] = []

    for position_id in plan.project_order:
        if len(added) >= limit:
            break
        bigger = promote(current_plan, position_id, profile=profile, evidence=everything)
        if bigger is current_plan:
            continue

        position = bigger.positions[-1]
        key = position_key(position, by_id=evidence, model_id=model_id)
        lines = cache.get(key) if cache is not None else None
        if lines is None:
            lines = composer.write_position(position, evidence=evidence, profile=profile, role=role)

        solo = bigger.model_copy(update={"positions": (position,)})
        entry = build_content(solo, bullets={position_id: lines}, summary="")
        if verify_content(
            {position_id: lines},
            role=role,
            plan=solo,
            profile=profile,
            evidence=evidence,
            vocabulary=vocabulary,
            content=entry,
        ):
            break

        content = current.content.model_copy(
            update={"projects": (*current.content.projects, *entry.projects)}
        )
        attempt = render_as_is(current.profile, content, trims=current.trims)
        if attempt.violations:
            break

        current, current_plan = attempt, bigger
        written[position_id] = lines
        added.append(position_id)

    shown = {entry.label for entry in current.content.projects}
    leftovers = link_entries(current_plan, shown=shown, profile=profile, evidence=everything)
    current = fit_link_line(current, leftovers)

    return FillResult(current, current_plan, written, tuple(added))
