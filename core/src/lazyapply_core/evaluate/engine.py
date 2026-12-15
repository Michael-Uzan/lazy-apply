"""The fit pipeline: judge, verify, decide.

Three steps, in this order, and the order is the design:

1. The model judges each requirement -- status, citations, one sentence.
2. The verifier checks the grounding and returns the canonical judgment:
   one entry per requirement, repeats collapsed. A judgment citing evidence
   that was never sent is a hard failure here.
3. Pure code computes coverage, score, verdict and gaps.

An ungrounded judgment must never reach step 3, because the verdict is what
the user acts on. Failing loudly beats a convincing report built on an
invented citation.

A rejected judgment is asked for once more before failing. The judge is not
deterministic, and the rejections seen in practice -- a requirement id the
model shortened, or answered as ``'nice-to-have'`` -- came right on the next
ask, while the failure threw away an extraction and a retrieval already paid
for. Dropping the bad entry instead was the alternative, and it is wrong: the
requirement it meant would count as unanswered, a NONE, so a STRONG the model
did find would quietly lower the verdict.

Bounded at one, as the composer's schema retry is: an answer that fails twice
says something about the question, and a third ask would only spend more to
say it again. Only ``CitationError`` is retried. A provider fault has already
been retried with backoff inside the SDK. The second ask carries no note about
what was wrong with the first, which would widen ``Evaluator`` and every fake
for a failure a plain re-ask already fixes.
"""

from __future__ import annotations

from lazyapply_core.config import Thresholds
from lazyapply_core.domain import (
    EvidencePack,
    FitReport,
    Profile,
    RequirementMatch,
    Role,
)
from lazyapply_core.evaluate.base import Evaluator
from lazyapply_core.evaluate.schema import Judgment
from lazyapply_core.evaluate.verdict import build_report
from lazyapply_core.evaluate.verifier import CitationError, verify


def evaluate_fit(
    role: Role,
    pack: EvidencePack,
    profile: Profile,
    *,
    evaluator: Evaluator,
    thresholds: Thresholds,
    profile_version: str,
) -> FitReport:
    """Judge ``pack`` against ``profile`` and return a grounded FitReport.

    Raises:
        EvaluationError: the model call failed or returned nothing usable.
        CitationError: a judgment is not grounded in the evidence sent, or
            one requirement was answered two different ways -- on two asks
            in a row.
    """
    try:
        judgment = verify(evaluator.judge(pack, profile), pack)
    except CitationError:
        judgment = verify(evaluator.judge(pack, profile), pack)

    return build_report(
        role,
        _to_matches(judgment, pack),
        profile_version=profile_version,
        thresholds=thresholds,
    )


def _to_matches(judgment: Judgment, pack: EvidencePack) -> tuple[RequirementMatch, ...]:
    """Wire schema to domain, attaching each requirement's retrieval score.

    The score comes from the pack, never from the response -- a model has no
    way to know a cosine distance, and asking it to echo one back would be an
    invitation to invent a number.
    """
    scores = {item.requirement.id: item.best_score for item in pack.items}

    return tuple(
        RequirementMatch(
            requirement_id=match.requirement_id,
            status=match.status,
            evidence_ids=tuple(match.evidence_ids),
            best_retrieval_score=scores.get(match.requirement_id),
            rationale=match.rationale,
        )
        for match in judgment.matches
    )
