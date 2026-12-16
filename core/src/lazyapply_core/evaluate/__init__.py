"""The evaluation layer: an EvidencePack in, a grounded FitReport out.

``build_evaluator`` is the only place that decides whether judgments come from
Claude or from the offline fake.
"""

from __future__ import annotations

from lazyapply_core.config import Settings
from lazyapply_core.evaluate.base import EvaluationError, Evaluator
from lazyapply_core.evaluate.cache import CachingEvaluator
from lazyapply_core.evaluate.engine import evaluate_fit
from lazyapply_core.evaluate.verifier import CitationError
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
) -> Evaluator:
    """The judge a command should use.

    Args:
        cached: reuse a stored judgment for an identical question. The evals
            pass False, because they measure the model as it answers now. The
            fake is never cached.
    """
    if fake:
        from lazyapply_core.evaluate.fake import OverlapEvaluator

        return OverlapEvaluator()

    from lazyapply_core.evaluate.claude import ClaudeEvaluator
    from lazyapply_core.llm import build_client

    context = run or Run.off()
    judge = ClaudeEvaluator(
        client=build_client(settings),
        model=settings.judgment_model,
        telemetry=context.telemetry,
        command=context.command,
        run=context.id,
    )
    if not cached:
        return judge

    return CachingEvaluator(
        judge, directory=settings.judgments_cache, model_id=settings.judgment_model, run=context
    )
