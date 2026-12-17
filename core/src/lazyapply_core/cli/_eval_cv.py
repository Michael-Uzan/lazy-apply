"""The wiring behind ``lazyapply eval --cv``.

Split from ``cli/eval.py`` for the reason ``_eval_print`` is: that file is the
retrieval eval's orchestration, and this is a second, unrelated pipeline --
fit check, then compose twice -- that would double it. Nothing here decides
anything; it builds what ``evals.cv.run_cv_evals`` needs and hands it over.

The fit check is repeated per case rather than shared with ``cli/cv.py``:
that helper rebuilds the embedder and the store on every call, which is right
for one posting and wasteful for a golden set, and widening it to serve this
caller would make ``cv`` harder to read for an eval's sake.
"""

from __future__ import annotations

from lazyapply_core.cli._shared import current_month, run_for
from lazyapply_core.compose import build_composer
from lazyapply_core.compose.base import Composer
from lazyapply_core.config import Settings
from lazyapply_core.embed import build_embedder
from lazyapply_core.evals.cv import CvEvalInput, CvMetrics, run_cv_evals
from lazyapply_core.evals.golden import GoldenCvCase, posting_text
from lazyapply_core.evaluate import build_evaluator, evaluate_fit
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.pipeline import ingest as run_ingest
from lazyapply_core.ingest.profile import load_profile, profile_version
from lazyapply_core.retrieve import build_extractor, extract_role
from lazyapply_core.retrieve.retriever import build_pack
from lazyapply_core.store import build_store
from lazyapply_core.telemetry import Run

_CV_TOP_K = 5
"""Candidates per requirement for the fit check behind a CV case.

Five rather than ``lazyapply cv``'s default of three: with the fake embedder,
which carries no semantics, three candidates leave the example posting
BORDERLINE and there is no CV to measure. The same value the offline CV check
in the workflow uses, for the same reason."""


def measure_cv(
    cases: tuple[GoldenCvCase, ...],
    settings: Settings,
    *,
    fake: bool,
    real: bool,
    in_memory: bool,
    no_telemetry: bool,
) -> tuple[CvMetrics, ...]:
    """Fit-check every case, then compose and measure it.

    ``fake`` governs the fit check (embedder, extractor, evaluator) and
    ``real`` governs only the composer, which is fake unless asked otherwise:
    a default that spends money is a default nobody runs.
    """
    fit_run = run_for("eval", settings, no_telemetry=no_telemetry)
    embedder = build_embedder(settings, fake=fake, run=fit_run)
    store = build_store(settings, in_memory=in_memory)
    if in_memory and store.count() == 0:
        run_ingest(settings, embedder=embedder, store=store)

    profile = load_profile(settings.profile_path)
    evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}

    inputs: list[CvEvalInput] = []
    for case in cases:
        role = extract_role(
            posting_text(settings.roles_dir, case.role),
            extractor=build_extractor(settings, fake=fake, run=fit_run),
            cache_dir=settings.roles_cache,
        )
        pack = build_pack(
            role,
            embedder=embedder,
            store=store,
            top_k=_CV_TOP_K,
            profile_id=profile.profile_id,
        )
        report = evaluate_fit(
            role,
            pack,
            profile,
            evaluator=build_evaluator(settings, fake=fake, run=fit_run, cached=False),
            thresholds=settings.thresholds,
            profile_version=profile_version(profile),
        )
        inputs.append(CvEvalInput(case=case, role=role, report=report))

    def composer_for(run: Run) -> Composer:
        return build_composer(settings, fake=not real, run=run)

    return run_cv_evals(
        inputs,
        profile=profile,
        evidence=evidence,
        composer_for=composer_for,
        run_factory=lambda: run_for("eval", settings, no_telemetry=no_telemetry),
        usage_log=settings.usage_log,
        now=current_month(),
    )
