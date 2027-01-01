"""The evaluation layer: an EvidencePack in, a grounded FitReport out.

``build_evaluator`` is the only place that decides whether judgments come from
Claude or from the offline fake.
"""

from __future__ import annotations

from typing import Any

from lazyapply_core.config import Settings
from lazyapply_core.evaluate.base import EvaluationError, Evaluator
from lazyapply_core.evaluate.cache import CachingEvaluator
from lazyapply_core.evaluate.engine import evaluate_fit
from lazyapply_core.evaluate.verifier import CitationError
from lazyapply_core.models import resolve
from lazyapply_core.telemetry import Run

__all__ = [
    "CitationError",
    "EvaluationError",
    "Evaluator",
    "build_evaluator",
    "evaluate_fit",
]


def build_evaluator(
    settings: Settings,
    *,
    fake: bool = False,
    run: Run | None = None,
    cached: bool = True,
    client: Any | None = None,
) -> Evaluator:
    """The judge a command should use.

    Args:
        cached: reuse a stored judgment for an identical question. The evals
            pass False, because they measure the model as it answers now. The
            fake is never cached.
        client: called in place of the one the settings choose.
    """
    if fake:
        from lazyapply_core.evaluate.fake import OverlapEvaluator

        return OverlapEvaluator()

    from lazyapply_core.evaluate.claude import ClaudeEvaluator
    from lazyapply_core.llm import build_client

    context = run or Run.off()
    model = resolve(settings.judgment_model)
    judge = ClaudeEvaluator(
        client=client if client is not None else build_client(settings),
        model=model,
        telemetry=context.telemetry,
        command=context.command,
        run=context.id,
    )
    if not cached:
        return judge

    return CachingEvaluator(judge, directory=settings.judgments_cache, model_id=model, run=context)
