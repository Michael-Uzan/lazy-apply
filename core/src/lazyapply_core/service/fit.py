"""The fit check as a function.

``fit`` and ``cv`` each ran this pipeline from a file path, and a route
handler has no file. This takes the posting as text and the profile as loaded
objects, and returns everything the next stage needs, so ``plan_cv`` and
``generate_cv`` start from a ``FitCheck`` instead of repeating the retrieval.
"""

from __future__ import annotations

from dataclasses import dataclass

from lazyapply_core.domain import Evidence, FitReport, Profile, Progress, Role, Stage, no_progress
from lazyapply_core.evaluate import evaluate_fit
from lazyapply_core.ingest.profile import profile_version
from lazyapply_core.retrieve import extract_role
from lazyapply_core.retrieve.retriever import build_pack
from lazyapply_core.service.deps import Deps


@dataclass(frozen=True)
class FitCheck:
    """A verdict, with the inputs it was reached from."""

    role: Role
    report: FitReport
    profile: Profile
    evidence: dict[str, Evidence]
    """Keyed by ``evidence_id``, the shape ``plan_for`` and ``compose_cv`` take."""


def check_fit(
    role_text: str,
    *,
    profile: Profile,
    evidence: dict[str, Evidence],
    deps: Deps,
    top_k: int,
    progress: Progress = no_progress,
) -> FitCheck:
    """Extract the posting's requirements, retrieve evidence from this
    profile only, judge it, and compute the verdict.

    Raises:
        ExtractionError, EmbeddingError, EvaluationError, CitationError: see
            ``USER_ERRORS``.
    """
    progress(Stage.EXTRACTING)
    role = extract_role(
        role_text, extractor=deps.extractor, cache_dir=deps.roles_cache, store=not deps.fake
    )
    progress(Stage.RETRIEVING)
    pack = build_pack(
        role,
        embedder=deps.embedder,
        store=deps.store,
        top_k=top_k,
        profile_id=profile.profile_id,
    )
    progress(Stage.JUDGING)
    report = evaluate_fit(
        role,
        pack,
        profile,
        evaluator=deps.evaluator,
        thresholds=deps.thresholds,
        profile_version=profile_version(profile),
    )

    return FitCheck(role=role, report=report, profile=profile, evidence=evidence)
