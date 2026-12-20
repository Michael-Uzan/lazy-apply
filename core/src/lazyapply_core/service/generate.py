"""Composing the CV as a function.

A thin call over ``compose_cv``, which already is the pipeline. What lives
here is the wiring the CLI used to do inline: which caches, and whether a
run's cache hits are worth logging.
"""

from __future__ import annotations

from lazyapply_core.compose.pipeline import ComposeResult, compose_cv
from lazyapply_core.domain import Progress, no_progress
from lazyapply_core.service.deps import Deps
from lazyapply_core.service.fit import FitCheck


def generate_cv(
    fit: FitCheck,
    *,
    deps: Deps,
    now: str,
    max_spend: float | None = None,
    progress: Progress = no_progress,
) -> ComposeResult:
    """Compose, verify and render the CV for a fit check, or reuse the stored
    one for the same plan.

    Raises:
        CompositionError: the verdict is not GENERATE, the run would cost more
            than ``max_spend``, or the CV could not be grounded or fitted to
            one page.
    """
    return compose_cv(
        now=now,
        report=fit.report,
        role=fit.role,
        profile=fit.profile,
        evidence=fit.evidence,
        limits=deps.limits,
        composer=deps.composer,
        # The fake makes no request, so there is none for a cache to save.
        run=None if deps.fake else deps.run,
        max_spend=max_spend,
        cache=deps.bullets,
        store=deps.cvs,
        titles=deps.titles,
        ranks=deps.ranks,
        progress=progress,
    )
