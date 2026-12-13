"""`lazyapply cv` -- render the CV, and `lazyapply plan` -- show what it would
say before any of it is written.

``--preview`` is the whole ``cv`` command until the composer exists: it
renders the template with the profile's real hard facts and placeholder
prose, so the layout can be judged before a single token is spent. ``plan``
runs the same pipeline as ``fit`` and stops one step earlier, at the
``SelectionPlan`` -- which evidence answers which requirement, and the cache
key that plan would be stored under. Both cost nothing beyond a fit check.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from lazyapply_core.cli._shared import (
    CacheDir,
    DataDir,
    Fake,
    InMemory,
    NoTelemetry,
    abort,
    current_month,
    run_for,
    settings_for,
)
from lazyapply_core.compose import build_composer
from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.cache import BulletCache, ProjectRankCache, TitleCache
from lazyapply_core.compose.estimate import CostEstimate
from lazyapply_core.compose.experience import opening_for
from lazyapply_core.compose.keys import plan_key
from lazyapply_core.compose.pipeline import compose_cv, plan_for, with_projects
from lazyapply_core.compose.preview import placeholder_content
from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.compose.store import CvStore
from lazyapply_core.config import MAX_POSITIONS, MAX_YEARS_BACK, Settings
from lazyapply_core.domain import (
    CutReason,
    Evidence,
    FitReport,
    Profile,
    Role,
    SelectionPlan,
    Verdict,
)
from lazyapply_core.embed import build_embedder
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.evaluate import CitationError, EvaluationError, build_evaluator, evaluate_fit
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.pipeline import ingest as run_ingest
from lazyapply_core.ingest.profile import load_profile, profile_id_for, profile_version
from lazyapply_core.retrieve import ExtractionError, build_extractor, extract_role
from lazyapply_core.retrieve.retriever import build_pack
from lazyapply_core.store import build_store
from lazyapply_core.telemetry import Run

Out = Annotated[Path, typer.Option("--out", help="Where to write the PDF.")]
Preview = Annotated[
    bool,
    typer.Option("--preview", help="Render placeholder prose instead of calling a model."),
]
RoleFile = Annotated[Path, typer.Argument(help="Plain-text job posting.")]
OptionalRoleFile = Annotated[
    Path | None,
    typer.Argument(help="Plain-text job posting. Omit it and pass --preview for a layout check."),
]
TopK = Annotated[int, typer.Option("--top-k", help="Candidates retrieved per requirement.")]
MaxSpend = Annotated[
    float | None,
    typer.Option(
        "--max-spend",
        help="Refuse to start if the CV could cost more than this, in USD.",
    ),
]


def cv(
    role_file: OptionalRoleFile = None,
    out: Out = Path("cv.pdf"),
    preview: Preview = False,
    top_k: TopK = 3,
    max_spend: MaxSpend = None,
    data_dir: DataDir = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    in_memory: InMemory = False,
    no_telemetry: NoTelemetry = False,
) -> None:
    """Render a CV to PDF.

    With ``--preview`` and no posting, renders the template with the profile's
    real hard facts and placeholder prose -- no model, no network, no spend.
    With a posting, runs the fit check and composes a tailored CV from it.
    """
    if preview == bool(role_file):
        raise abort("pass a role file, or --preview, but not both")

    # Imported here, not at module scope. ``cli/__init__`` imports every
    # command module to register it, so a module-level import would load
    # WeasyPrint for ``fit``, ``profile show`` and ``cost`` too -- none of
    # which render anything. That is not free: on Apple Silicon the native
    # libraries are off the loader's default search path, so the import
    # fails, WeasyPrint prints its installation banner, and
    # ``_dyld_bootstrap`` relaunches the whole process to retry. Every
    # command paid that banner and that relaunch.
    from lazyapply_core.compose.render.weasy import (
        FontUnavailableError,
        assert_fonts_available,
        render_pdf,
    )

    settings = settings_for(data_dir, cache_dir)
    run = run_for("cv", settings, no_telemetry=no_telemetry)

    # A missing or malformed profile.json, or a font the machine doesn't have,
    # is a mistake for the user to fix -- not a crash to debug. Same stance as
    # fit.py: name the problem and stop, no traceback.
    try:
        assert_fonts_available()

        if role_file is not None:
            rendered, trims, estimate, reused = _compose(
                role_file,
                settings,
                top_k=top_k,
                fake=fake,
                in_memory=in_memory,
                run=run,
                max_spend=max_spend,
            )
        else:
            profile = load_profile(settings.profile_path)
            rendered, trims = render_pdf(assemble(profile, placeholder_content(profile))), 0
            estimate, reused = None, False
    except (
        ParseError,
        FontUnavailableError,
        ExtractionError,
        EmbeddingError,
        EvaluationError,
        CitationError,
        CompositionError,
        ValueError,
    ) as exc:
        raise abort(str(exc)) from exc

    out.write_bytes(rendered.pdf)

    # Before the PDF line, not after: the cost is what the user came to this
    # command uncertain about, and --preview has none to report.
    if estimate is not None:
        typer.echo(estimate.summary())

    pages = rendered.page_count
    trimmed = f", {trims} bullet{'s' if trims != 1 else ''} trimmed" if trims else ""
    from_store = ", reused" if reused else ""
    typer.echo(f"wrote {out}  ({pages} page{'s' if pages != 1 else ''}{trimmed}{from_store})")


def _compose(
    role_file: Path,
    settings: Settings,
    *,
    top_k: int,
    fake: bool,
    in_memory: bool,
    run: Run,
    max_spend: float | None = None,
) -> tuple[RenderedCv, int, CostEstimate, bool]:
    """Fit check, then compose. Shares ``_plan_inputs`` with ``plan``."""
    if not role_file.is_file():
        raise abort(f"role file not found: {role_file}")

    role, report, profile, evidence = _plan_inputs(
        role_file, settings, top_k=top_k, fake=fake, in_memory=in_memory, run=run
    )
    result = compose_cv(
        now=current_month(),
        report=report,
        role=role,
        profile=profile,
        evidence={ev.evidence_id: ev for ev in evidence},
        composer=build_composer(settings, fake=fake, run=run),
        # The fake makes no request, so there is none for a cache to save.
        run=None if fake else run,
        max_spend=max_spend,
        cache=BulletCache(settings.bullets_cache),
        store=CvStore(settings.cvs_cache),
        titles=TitleCache(settings.titles_cache),
        ranks=ProjectRankCache(settings.project_ranks_cache),
    )

    return result.rendered, result.trims, result.estimate, result.reused


def plan(
    role_file: RoleFile,
    top_k: TopK = 3,
    data_dir: DataDir = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    in_memory: InMemory = False,
    no_telemetry: NoTelemetry = False,
) -> None:
    """Show what the composer would be asked to write, and the cache key.

    Costs nothing beyond the fit check it runs, and one small call to pick the
    summary's title when ``looking_for`` is set. Useful on its own: two
    postings that print the same plan_key will produce the same CV, which is
    visible here before any composing happens.
    """
    settings = settings_for(data_dir, cache_dir)
    run = run_for("plan", settings, no_telemetry=no_telemetry)

    if not role_file.is_file():
        raise abort(f"role file not found: {role_file}")

    try:
        role, report, profile, evidence = _plan_inputs(
            role_file, settings, top_k=top_k, fake=fake, in_memory=in_memory, run=run
        )
        # Inside the try, not after it: build_plan refuses employment evidence
        # whose employer is not in profile.json, which is a data mistake for
        # the user to fix and must read as one rather than as a traceback.
        opening = ""
        composer = build_composer(settings, fake=fake, run=run)
        if report.verdict is Verdict.GENERATE:
            cache = TitleCache(settings.titles_cache)
            opening = opening_for(role, profile, composer=composer, cache=cache)
        by_id = {ev.evidence_id: ev for ev in evidence}
        selection = plan_for(
            report=report,
            role=role,
            profile=profile,
            evidence=by_id,
            now=current_month(),
            opening=opening,
        )
        if report.verdict is Verdict.GENERATE:
            selection = with_projects(
                selection,
                role=role,
                profile=profile,
                evidence=by_id,
                composer=composer,
                ranks=ProjectRankCache(settings.project_ranks_cache),
            )
    except (
        ParseError,
        ExtractionError,
        EmbeddingError,
        EvaluationError,
        CitationError,
        CompositionError,
        ValueError,
    ) as exc:
        raise abort(str(exc)) from exc

    by_id = {ev.evidence_id: ev for ev in evidence}

    typer.echo(f"{role.title}\nverdict   {report.verdict.value.upper()}")

    for position in selection.positions:
        typer.echo(f"\n{position.label}  ({position.period})")
        for entry in position.entries:
            ids = ", ".join(entry.evidence_ids)
            typer.echo(f"  rank {entry.rank}  {entry.requirement_id:<28}  {ids}")

    if selection.project_order:
        typer.echo(f"\nprojects ranked  {', '.join(selection.project_order)}")

    _print_cuts(selection)

    # composition_model, not judgment_model: the key identifies the bullets a
    # composer will write, not the verdict an evaluator reached about them.
    key = plan_key(selection, by_id=by_id, model_id=settings.composition_model)
    if selection.summary_opening:
        typer.echo(f"\nsummary opens: {selection.summary_opening}")
    typer.echo(f"\nplan_key  {key}")


_CUT_REASONS = {
    CutReason.TOO_OLD: f"ended over {MAX_YEARS_BACK} years ago",
    CutReason.TOO_MANY: f"beyond the newest {MAX_POSITIONS} jobs",
}


def _print_cuts(selection: SelectionPlan) -> None:
    """One line per job left off the page and why, then any must-have that
    job was the only evidence for. Information only: the verdict is about fit,
    and the candidate did the work."""
    for cut in selection.cut:
        typer.echo(f"cut   {cut.label}  ({cut.period})  {_CUT_REASONS[cut.reason]}")
        for requirement_id in cut.lost_must_haves:
            typer.echo(f"      must-have {requirement_id} is now covered by no job on the page")


def _plan_inputs(
    role_file: Path,
    settings: Settings,
    *,
    top_k: int,
    fake: bool,
    in_memory: bool,
    run: Run,
) -> tuple[Role, FitReport, Profile, tuple[Evidence, ...]]:
    """Everything build_plan needs: the role, the report, the hard facts and
    the evidence the citations point at.

    Written out rather than reusing ``fit._pipeline`` -- that helper returns
    only ``(role, report)``, and widening its return type to also serve this
    caller would make ``fit`` harder to read for a second command's sake.
    """
    profile = load_profile(settings.profile_path)
    embedder = build_embedder(settings, fake=fake, run=run)
    store = build_store(settings, in_memory=in_memory)
    if in_memory and store.count() == 0:
        run_ingest(settings, embedder=embedder, store=store)

    role = extract_role(
        role_file.read_text(),
        extractor=build_extractor(settings, fake=fake, run=run),
        cache_dir=settings.roles_cache,
    )
    pack = build_pack(
        role, embedder=embedder, store=store, top_k=top_k, profile_id=profile_id_for(settings)
    )

    report = evaluate_fit(
        role,
        pack,
        profile,
        evaluator=build_evaluator(settings, fake=fake, run=run),
        thresholds=settings.thresholds,
        profile_version=profile_version(profile),
    )
    return role, report, profile, load_evidence_dir(settings.evidence_dir)
