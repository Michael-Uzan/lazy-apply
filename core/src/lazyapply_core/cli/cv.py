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

from lazyapply_core.applications import output_dir, save_application
from lazyapply_core.cli._shared import (
    CacheDir,
    DataDir,
    Fake,
    NoTelemetry,
    ProfileName,
    abort,
    current_month,
    run_for,
    settings_for,
)
from lazyapply_core.compose.preview import placeholder_content
from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.config import CvLimits
from lazyapply_core.domain import (
    CutReason,
    SelectionPlan,
)
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.models import resolve
from lazyapply_core.service import (
    USER_ERRORS,
    build_deps,
    check_fit,
    generate_cv,
    plan_cv,
)

PREVIEW_FILE = "preview.pdf"
"""What ``--preview`` writes into the output folder when ``--out`` is not given."""

Out = Annotated[
    Path | None,
    typer.Option("--out", help="Write the PDF to exactly this file. No folder, no record."),
]
OutDir = Annotated[
    Path | None,
    typer.Option(
        "--out-dir",
        help=(
            "Where per-application folders go. "
            "Default: the output folder from settings, then <profile>/."
        ),
    ),
]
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
    out: Out = None,
    out_dir: OutDir = None,
    preview: Preview = False,
    top_k: TopK = 3,
    max_spend: MaxSpend = None,
    data_dir: DataDir = None,
    profile_name: ProfileName = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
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

    settings = settings_for(data_dir, profile_name, cache_dir)
    run = run_for("cv", settings, no_telemetry=no_telemetry)
    check = None

    user_errors: tuple[type[Exception], ...] = (*USER_ERRORS, FontUnavailableError)

    # A missing or malformed profile.json, or a font the machine doesn't have,
    # is a mistake for the user to fix -- not a crash to debug. Same stance as
    # fit.py: name the problem and stop, no traceback.
    try:
        assert_fonts_available()

        if role_file is not None:
            if not role_file.is_file():
                raise abort(f"role file not found: {role_file}")

            profile = load_profile(settings.profile_path)
            if out is None:
                out_dir = output_dir(settings, profile.profile_id, out_dir)
            evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
            deps = build_deps(settings, fake=fake, run=run)
            check = check_fit(
                role_file.read_text(), profile=profile, evidence=evidence, deps=deps, top_k=top_k
            )
            result = generate_cv(check, deps=deps, now=current_month(), max_spend=max_spend)
            rendered, trims = result.rendered, result.trims
            estimate, reused, key = result.estimate, result.reused, result.plan_key
        else:
            profile = load_profile(settings.profile_path)
            if out is None:
                # Never the working directory: the page carries real contact
                # details, and from ``core/`` that is inside the repo.
                folder = output_dir(settings, profile.profile_id, out_dir)
                folder.mkdir(parents=True, exist_ok=True)
                out = folder / PREVIEW_FILE
            rendered, trims = render_pdf(assemble(profile, placeholder_content(profile))), 0
            estimate, reused, key = None, False, None
    except user_errors as exc:
        raise abort(str(exc)) from exc

    if out is not None:
        target = out
        target.write_bytes(rendered.pdf)
    elif out_dir is not None and check and key and role_file:
        target = save_application(
            check,
            pdf=rendered.pdf,
            plan_key=key,
            posting_file=role_file.name,
            out_dir=out_dir,
        )
    else:
        raise abort("nowhere to write the PDF")

    # Before the PDF line, not after: the cost is what the user came to this
    # command uncertain about, and --preview has none to report.
    if estimate is not None:
        typer.echo(estimate.summary())

    pages = rendered.page_count
    trimmed = f", {trims} bullet{'s' if trims != 1 else ''} trimmed" if trims else ""
    from_store = ", reused" if reused else ""
    typer.echo(f"wrote {target}  ({pages} page{'s' if pages != 1 else ''}{trimmed}{from_store})")
    if key is not None:
        typer.echo(f"plan_key  {key}")


def plan(
    role_file: RoleFile,
    top_k: TopK = 3,
    data_dir: DataDir = None,
    profile_name: ProfileName = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    no_telemetry: NoTelemetry = False,
) -> None:
    """Show what the composer would be asked to write, and the cache key.

    Costs nothing beyond the fit check it runs, and one small call to pick the
    summary's title when ``looking_for`` is set. Useful on its own: two
    postings that print the same plan_key will produce the same CV, which is
    visible here before any composing happens.
    """
    settings = settings_for(data_dir, profile_name, cache_dir)
    run = run_for("plan", settings, no_telemetry=no_telemetry)

    if not role_file.is_file():
        raise abort(f"role file not found: {role_file}")

    try:
        profile = load_profile(settings.profile_path)
        evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
        deps = build_deps(settings, fake=fake, run=run)
        check = check_fit(
            role_file.read_text(), profile=profile, evidence=evidence, deps=deps, top_k=top_k
        )
        # Inside the try, not after it: planning refuses employment evidence
        # whose employer is not in profile.json, which is a data mistake for
        # the user to fix and must read as one rather than as a traceback.
        # composition_model, not judgment_model: the key identifies the bullets
        # a composer will write, not the verdict an evaluator reached.
        cv_plan = plan_cv(
            check, deps=deps, now=current_month(), model_id=resolve(settings.composition_model)
        )
    except USER_ERRORS as exc:
        raise abort(str(exc)) from exc

    role, report, selection = check.role, check.report, cv_plan.selection

    typer.echo(f"{role.title}\nverdict   {report.verdict.value.upper()}")

    for position in selection.positions:
        typer.echo(f"\n{position.label}  ({position.period})")
        for entry in position.entries:
            ids = ", ".join(entry.evidence_ids)
            typer.echo(f"  rank {entry.rank}  {entry.requirement_id:<28}  {ids}")

    if selection.project_order:
        typer.echo(f"\nprojects ranked  {', '.join(selection.project_order)}")

    _print_cuts(selection, deps.limits)

    if selection.summary_opening:
        typer.echo(f"\nsummary opens: {selection.summary_opening}")
    typer.echo(f"\nplan_key  {cv_plan.plan_key}")


def _cut_reason(reason: CutReason, limits: CvLimits) -> str:
    """Why a job was cut, with the number that cut it."""
    if reason is CutReason.TOO_OLD:
        years = limits.max_years_back

        return f"ended over {f'{years} years' if years > 1 else 'a year'} ago"

    jobs = limits.max_positions

    return f"beyond the newest {f'{jobs} jobs' if jobs > 1 else 'job'}"


def _print_cuts(selection: SelectionPlan, limits: CvLimits) -> None:
    """One line per job left off the page and why, then any must-have that
    job was the only evidence for. Information only: the verdict is about fit,
    and the candidate did the work."""
    for cut in selection.cut:
        typer.echo(f"cut   {cut.label}  ({cut.period})  {_cut_reason(cut.reason, limits)}")
        for requirement_id in cut.lost_must_haves:
            typer.echo(f"      must-have {requirement_id} is now covered by no job on the page")
