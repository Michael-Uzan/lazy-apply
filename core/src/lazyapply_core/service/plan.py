"""What a CV would be asked to say, and the key it would be stored under.

``plan`` and ``cv`` each built this by hand, and a plan that skipped a step
printed a key no ``cv`` run would ever look up. One function builds it, so the
two cannot disagree about which CV a posting produces.
"""

from __future__ import annotations

from dataclasses import dataclass

from lazyapply_core.compose.experience import opening_for
from lazyapply_core.compose.keys import plan_key
from lazyapply_core.compose.pipeline import plan_for, with_projects
from lazyapply_core.domain import SelectionPlan, Verdict
from lazyapply_core.service.deps import Deps
from lazyapply_core.service.fit import FitCheck


@dataclass(frozen=True)
class CvPlan:
    selection: SelectionPlan
    plan_key: str


def plan_cv(fit: FitCheck, *, deps: Deps, now: str, model_id: str) -> CvPlan:
    """The plan a ``generate_cv`` run would compose against, and its key.

    Two small model calls happen, the summary's title and the project
    ranking, and only on a GENERATE verdict: a posting already refused costs
    nothing. ``model_id`` identifies the composer whose bullets the key stands
    for, so it is the composition model, not the fit evaluator's.

    Raises:
        ValueError: when employment evidence names an employer that is not in
            the profile.
    """
    generate = fit.report.verdict is Verdict.GENERATE
    opening = ""
    if generate:
        opening = opening_for(fit.role, fit.profile, composer=deps.composer, cache=deps.titles)

    selection = plan_for(
        report=fit.report,
        role=fit.role,
        profile=fit.profile,
        evidence=fit.evidence,
        now=now,
        opening=opening,
        limits=deps.limits,
    )
    if generate:
        selection = with_projects(
            selection,
            role=fit.role,
            profile=fit.profile,
            evidence=fit.evidence,
            composer=deps.composer,
            ranks=deps.ranks,
            limits=deps.limits,
        )

    key = plan_key(selection, by_id=fit.evidence, model_id=model_id)

    return CvPlan(selection=selection, plan_key=key)
