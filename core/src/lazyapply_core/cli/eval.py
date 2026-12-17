"""`lazyapply eval` — measure retrieval and the model's judgment.

Three numbers, against the hand-labelled set in ``core/evals/golden.yaml``:

- recall@k and MRR: did retrieval find the right evidence, and how far down?
- agreement: did the model's status match a person's, and in which direction?

Cost: one batched query-embedding request per posting, plus one Haiku call per
posting unless ``--retrieval-only``. Both are fractions of a cent, but the
flag exists because repeated sweeps add up.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from lazyapply_core.cli._eval_cv import measure_cv
from lazyapply_core.cli._eval_print import (
    print_cv,
    print_margins,
    print_matching,
    print_retrieval,
    print_revisions,
)
from lazyapply_core.cli._eval_revise import measure_revisions
from lazyapply_core.cli._shared import (
    CacheDir,
    DataDir,
    Fake,
    InMemory,
    NoTelemetry,
    ProfileName,
    abort,
    run_for,
    settings_for,
)
from lazyapply_core.compose.base import CompositionError
from lazyapply_core.config import Settings
from lazyapply_core.domain import EvidencePack, Profile, Role
from lazyapply_core.embed import build_embedder
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.evals.golden import (
    DEFAULT_GOLDEN_PATH,
    GoldenCase,
    GoldenError,
    load_golden,
    posting_text,
)
from lazyapply_core.evals.runner import (
    LabelDriftError,
    MatchingScore,
    RetrievalScore,
    ThresholdMargin,
    score_matching,
    score_retrieval,
    score_thresholds,
)
from lazyapply_core.evaluate import CitationError, EvaluationError, build_evaluator, evaluate_fit
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.pipeline import ingest as run_ingest
from lazyapply_core.ingest.profile import load_profile, profile_id_for, profile_version
from lazyapply_core.retrieve import ExtractionError, build_extractor, extract_role
from lazyapply_core.retrieve.retriever import build_pack
from lazyapply_core.store import build_store
from lazyapply_core.telemetry import Run

_MAX_SWEEP_K = 5
"""Widest cutoff a sweep reports. Beyond this the prompt carries more
irrelevant evidence than a judgment benefits from."""

Golden = Annotated[
    Path | None,
    typer.Option("--golden", help="Golden set. Defaults to core/evals/golden.yaml."),
]
TopK = Annotated[int, typer.Option("--top-k", help="Candidates retrieved per requirement.")]
RetrievalOnly = Annotated[
    bool, typer.Option("--retrieval-only", help="Skip the model call; measure retrieval only.")
]
Sweep = Annotated[
    bool,
    typer.Option("--sweep", help=f"Score every cutoff from 1 to {_MAX_SWEEP_K} to choose --top-k."),
]
Cv = Annotated[
    bool,
    typer.Option("--cv", help="Measure the composed CV instead of retrieval and judgment."),
]
Real = Annotated[
    bool,
    typer.Option("--real", help="With --cv: compose with Claude instead of the fake. Costs money."),
]


def eval_(
    golden: Golden = None,
    top_k: TopK = 3,
    sweep: Sweep = False,
    retrieval_only: RetrievalOnly = False,
    cv: Cv = False,
    real: Real = False,
    data_dir: DataDir = None,
    profile_name: ProfileName = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    in_memory: InMemory = False,
    no_telemetry: NoTelemetry = False,
) -> None:
    """Score retrieval and judgment against the hand-labelled golden set."""
    settings = settings_for(data_dir, profile_name, cache_dir)
    if golden is None and not DEFAULT_GOLDEN_PATH.is_file():
        raise abort("eval needs a clone of the repository: the golden set is not installed")
    run = run_for("eval", settings, no_telemetry=no_telemetry)

    if cv:
        _eval_cv(
            golden,
            settings,
            fake=fake,
            real=real,
            in_memory=in_memory,
            no_telemetry=no_telemetry,
        )
        return

    if real:
        raise abort("--real only applies to --cv")

    try:
        golden_set = load_golden(golden or DEFAULT_GOLDEN_PATH)
        # One pack, built at the widest cutoff we will report. A retrieved
        # vector does not depend on k, so sweeping costs no extra embedding
        # requests -- which matters on a 3 RPM free tier.
        cutoffs = tuple(range(1, _MAX_SWEEP_K + 1)) if sweep else (top_k,)
        retrieval, matching, margins = _measure(
            golden_set.cases,
            settings,
            cutoffs=cutoffs,
            retrieval_only=retrieval_only,
            fake=fake,
            in_memory=in_memory,
            run=run,
        )
    except LabelDriftError as exc:
        raise abort(f"{exc}{_drift_hint(fake)}") from exc
    except (
        GoldenError,
        ParseError,
        ExtractionError,
        EmbeddingError,
        EvaluationError,
        CitationError,
        ValueError,
    ) as exc:
        raise abort(str(exc)) from exc

    print_retrieval(retrieval)
    if matching:
        print_matching(matching, settings.judgment_model)
    print_margins(margins, settings)


def _eval_cv(
    golden: Path | None,
    settings: Settings,
    *,
    fake: bool,
    real: bool,
    in_memory: bool,
    no_telemetry: bool,
) -> None:
    """The ``--cv`` branch: no retrieval table, no judgment, just the page."""
    try:
        cv_cases = load_golden(golden or DEFAULT_GOLDEN_PATH).cv_cases
        metrics = measure_cv(
            cv_cases,
            settings,
            fake=fake,
            real=real,
            in_memory=in_memory,
            no_telemetry=no_telemetry,
        )
        revisions = measure_revisions(cv_cases, settings)
    except LabelDriftError as exc:
        raise abort(f"{exc}{_drift_hint(fake)}") from exc
    except GoldenError as exc:
        raise abort(str(exc)) from exc
    except (
        ParseError,
        ExtractionError,
        EmbeddingError,
        EvaluationError,
        CitationError,
        CompositionError,
        # build_plan raises it for employment evidence whose employer is not in
        # profile.json: a data mistake to report, as `cv` and `plan` do.
        ValueError,
    ) as exc:
        raise abort(f"{exc}{_drift_hint(fake)}") from exc

    print_cv(metrics, settings.composition_model if real else "fake composer")
    print_revisions(revisions)


def _drift_hint(fake: bool) -> str:
    """With ``--fake`` and a cold cache the ids come from the canned extractor
    rather than from the posting, so the drift is the flag's doing, not the
    labels'. Say so, with the fix."""
    if not fake:
        return ""
    return (
        "\n\n--fake uses a canned extractor whose requirement ids differ from the "
        "labelled\nones. Seed the real extractions instead:\n"
        "  cp -r data/example/cache/roles <your --cache-dir>/"
    )


def _measure(
    cases: tuple[GoldenCase, ...],
    settings: Settings,
    *,
    cutoffs: tuple[int, ...],
    retrieval_only: bool,
    fake: bool,
    in_memory: bool,
    run: Run,
) -> tuple[list[RetrievalScore], list[MatchingScore], list[ThresholdMargin]]:
    embedder = build_embedder(settings, fake=fake, run=run)
    store = build_store(settings, in_memory=in_memory)
    if in_memory and store.count() == 0:
        run_ingest(settings, embedder=embedder, store=store)

    # Loaded once: the hard facts do not change between postings, and a
    # malformed profile.json should fail before any model call is paid for.
    profile = None if retrieval_only else load_profile(settings.profile_path)

    retrieval: list[RetrievalScore] = []
    matching: list[MatchingScore] = []
    margins: list[ThresholdMargin] = []

    for case in cases:
        role = extract_role(
            posting_text(settings.roles_dir, case.role),
            extractor=build_extractor(settings, fake=fake, run=run),
            cache_dir=settings.roles_cache,
        )
        pack = build_pack(
            role,
            embedder=embedder,
            store=store,
            top_k=max(cutoffs),
            profile_id=profile_id_for(settings),
        )
        retrieval += [score_retrieval(case, pack, k=k) for k in cutoffs]
        margins.append(score_thresholds(case, role, settings.thresholds))

        if profile is not None:
            matching.append(_judge(case, role, pack, profile, settings, fake=fake, run=run))

    return retrieval, matching, margins


def _judge(
    case: GoldenCase,
    role: Role,
    pack: EvidencePack,
    profile: Profile,
    settings: Settings,
    *,
    fake: bool,
    run: Run,
) -> MatchingScore:
    report = evaluate_fit(
        role,
        pack,
        profile,
        evaluator=build_evaluator(settings, fake=fake, run=run, cached=False),
        thresholds=settings.thresholds,
        profile_version=profile_version(profile),
    )
    return score_matching(case, report)
