"""`lazyapply fit` — the Phase 1 deliverable.

Runs the whole pipeline: extract requirements, retrieve per requirement, judge
against the evidence and the hard facts, verify the citations, compute the
verdict. Everything printed here is auditable -- every status carries the ids
it was based on, and the verdict is arithmetic over the statuses rather than
an opinion.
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
    ProfileName,
    abort,
    run_for,
    settings_for,
)
from lazyapply_core.domain import FitReport, RequirementKind, Role, Verdict
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.service import USER_ERRORS, build_deps, check_fit

RoleFile = Annotated[Path, typer.Argument(help="Plain-text job posting.")]
TopK = Annotated[int, typer.Option("--top-k", help="Candidates retrieved per requirement.")]
JsonOut = Annotated[
    Path | None,
    typer.Option("--json-out", help="Also write the report as JSON, for Phase 2's CV agent."),
]

_STATUS_WIDTH = 8
"""Pads the status column so requirement ids line up beneath each other."""

_INDENT = " " * 10
"""Aligns rationales and citations under their requirement."""

_COLOUR = {
    Verdict.GENERATE: typer.colors.GREEN,
    Verdict.BORDERLINE: typer.colors.YELLOW,
    Verdict.SKIP: typer.colors.RED,
}


def fit(
    role_file: RoleFile,
    top_k: TopK = 3,
    json_out: JsonOut = None,
    data_dir: DataDir = None,
    profile_name: ProfileName = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    in_memory: InMemory = False,
    no_telemetry: NoTelemetry = False,
) -> None:
    """Decide whether the profile fits a job posting, with citations."""
    settings = settings_for(data_dir, profile_name, cache_dir)
    run = run_for("fit", settings, no_telemetry=no_telemetry)

    if not role_file.is_file():
        raise abort(f"role file not found: {role_file}")

    try:
        profile = load_profile(settings.profile_path)
        evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
        deps = build_deps(settings, fake=fake, in_memory=in_memory, run=run)
        check = check_fit(
            role_file.read_text(), profile=profile, evidence=evidence, deps=deps, top_k=top_k
        )
    except USER_ERRORS as exc:
        raise abort(str(exc)) from exc

    role, report = check.role, check.report
    _print(role, report)

    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(report.model_dump_json(indent=2))
        typer.echo(f"\nwrote {json_out}")


def _print(role: Role, report: FitReport) -> None:
    header = role.title if not role.company else f"{role.title} — {role.company}"
    typer.echo(f"{header}\nrole_id   {report.role_id}\nprofile   {report.profile_version}\n")

    typer.secho(f"verdict   {report.verdict.value.upper()}", fg=_COLOUR[report.verdict], bold=True)
    typer.echo(f"coverage  {report.must_have_coverage:.0%} of must-haves (partials count half)")
    typer.echo(f"score     {report.score}/100\n")

    kinds = {r.id: r.kind for r in role.requirements}
    for match in report.matches:
        kind = kinds[match.requirement_id]
        typer.echo(f"{match.status.value:<{_STATUS_WIDTH}}  {match.requirement_id}  [{kind.label}]")
        typer.echo(f"{_INDENT}{match.rationale}")
        for evidence_id in match.evidence_ids:
            typer.echo(f"{_INDENT}→ {evidence_id}")

    _print_gaps(report, kinds)


def _print_gaps(report: FitReport, kinds: dict[str, RequirementKind]) -> None:
    if not report.gaps:
        typer.echo("\nNo unmet requirements.")
        return

    # Derived from the statuses above, never generated -- a gap list that
    # disagreed with the report it came from would be unexplainable.
    typer.echo("")
    typer.secho(f"Gaps ({len(report.gaps)}):", bold=True)
    for requirement_id in report.gaps:
        typer.echo(f"  - {requirement_id} [{kinds[requirement_id].label}]")

    # Counted off the enum, not off the printed label. Comparing display text
    # would break silently the moment the label was reworded.
    unmet = sum(1 for rid in report.gaps if kinds[rid] is RequirementKind.MUST_HAVE)
    if unmet:
        typer.echo(f"\n{unmet} must-have(s) unmet.")
