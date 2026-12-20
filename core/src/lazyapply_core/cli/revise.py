"""`lazyapply moves` -- what may be done to a stored CV, and `lazyapply revise`
-- do one of it, or take the last one back.

Both take the ``plan_key`` that ``cv`` prints. ``revise`` takes its target and
move as text and builds a ``Revision`` from them, which is where an illegal pair
(``summary`` with ``drop``) stops: the model that holds the menu refuses to be
built. A pydantic error is not a sentence to show a user, so it is cut to its
message here.

Neither command takes free text. ``--term`` is the one string, and the service
checks it against the list ``moves`` printed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from lazyapply_core.applications import find_application, output_dir
from lazyapply_core.cli._shared import (
    CacheDir,
    DataDir,
    Fake,
    NoTelemetry,
    ProfileName,
    abort,
    run_for,
    settings_for,
)
from lazyapply_core.config import Settings
from lazyapply_core.domain import Profile, Revision
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.service import (
    USER_ERRORS,
    Moves,
    available_moves,
    build_deps,
    current_cv,
    pdf_file_name,
    revise_cv,
    undo_cv,
)

PlanKey = Annotated[str, typer.Argument(help="The plan_key `lazyapply cv` printed.")]
TargetOption = Annotated[
    str | None,
    typer.Option(
        "--target", help="summary, bullet:<position>:<index> or project:<position> (see `moves`)."
    ),
]
MoveOption = Annotated[
    str | None,
    typer.Option("--move", help="shorter, emphasize, different_example, regenerate, drop."),
]
TermOption = Annotated[
    str | None, typer.Option("--term", help="With emphasize only: a term `moves` lists as allowed.")
]
Undo = Annotated[bool, typer.Option("--undo", help="Go back to the version this one came from.")]
Out = Annotated[Path | None, typer.Option("--out", help="Write the PDF to exactly this file.")]
OutDir = Annotated[
    Path | None,
    typer.Option(
        "--out-dir",
        help=(
            "Where `cv` put its folders. Default: the output folder from settings, then <profile>/."
        ),
    ),
]


def moves(
    plan_key: PlanKey,
    data_dir: DataDir = None,
    profile_name: ProfileName = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    no_telemetry: NoTelemetry = False,
) -> None:
    """List what can be done to a stored CV. No model call."""
    settings = settings_for(data_dir, profile_name, cache_dir)
    run = run_for("moves", settings, no_telemetry=no_telemetry)

    try:
        profile = load_profile(settings.profile_path)
        evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
        deps = build_deps(settings, fake=fake, run=run)
        menu = available_moves(plan_key, profile=profile, evidence=evidence, deps=deps)
    except USER_ERRORS as exc:
        raise abort(str(exc)) from exc

    for item in menu.targets:
        typer.echo(f"{item.target.spec()}  {', '.join(move.value for move in item.moves) or '-'}")
        typer.echo(f"    {item.label[:90]}")

    _print_terms(menu)
    for suggestion in menu.suggestions:
        revision = suggestion.revision
        term = f" --term {revision.term}" if revision.term else ""
        typer.echo(
            f"\nsuggest  --target {revision.target.spec()} --move {revision.move.value}{term}"
            f"\n    {suggestion.reason}"
        )


def _print_terms(menu: Moves) -> None:
    """Allowed and greyed terms, once per position rather than once per line."""
    shown: set[tuple[str, ...]] = set()
    for item in menu.targets:
        if item.terms is None or item.terms.allowed in shown:
            continue
        shown.add(item.terms.allowed)
        where = item.target.position_id or "summary"
        typer.echo(f"\nterms for {where}: {', '.join(item.terms.allowed) or '-'}")
        for greyed in item.terms.greyed:
            typer.echo(f"    not {greyed.term}: {greyed.reason}")


def _pdf_path(
    out: Path | None, out_dir: Path | None, plan_key: str, settings: Settings, profile: Profile
) -> Path:
    """Where the revised PDF goes: ``--out``, else the CV's own application
    folder. With neither it refuses. It used to write ``cv.pdf`` into the
    working directory, which from a clone put a real CV inside the repo: a
    later ``cv`` run on the same posting takes the folder's record, so an old
    key finds nothing."""
    if out is not None:
        return out
    folder = find_application(output_dir(settings, profile.profile_id, out_dir), plan_key)
    if folder is None:
        raise abort(
            f"no application folder holds {plan_key}: a later `cv` run on the same posting "
            "takes its place, and `cv --out` makes none. Pass --out FILE to say where to write."
        )

    return folder / pdf_file_name(profile.name)


def revise(
    plan_key: PlanKey,
    target: TargetOption = None,
    move: MoveOption = None,
    term: TermOption = None,
    undo: Undo = False,
    out: Out = None,
    out_dir: OutDir = None,
    data_dir: DataDir = None,
    profile_name: ProfileName = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    no_telemetry: NoTelemetry = False,
) -> None:
    """Revise a stored CV by one move, or undo the last revision.

    Writes the live version's PDF to ``--out`` and says which version it is. A
    refused move changes nothing.
    """
    if undo == (target is not None or move is not None):
        raise abort("pass --target and --move, or --undo, but not both")
    if not undo and (target is None or move is None):
        raise abort("pass both --target and --move")

    # Deferred for the reason ``cv`` defers it: WeasyPrint's native libraries.
    from lazyapply_core.compose.render.weasy import FontUnavailableError, assert_fonts_available

    user_errors: tuple[type[Exception], ...] = (*USER_ERRORS, FontUnavailableError)
    settings = settings_for(data_dir, profile_name, cache_dir)
    run = run_for("revise", settings, no_telemetry=no_telemetry)

    try:
        profile = load_profile(settings.profile_path)
        # The path is settled before the move, so a refusal stores nothing, and
        # after ``current_cv``, so an unknown key or another profile's CV is
        # reported as that and not as a missing folder.
        if undo:
            deps = build_deps(settings, fake=fake, run=run, search=False)
            current_cv(plan_key, deps=deps, profile_id=profile.profile_id)
            pdf_path = _pdf_path(out, out_dir, plan_key, settings, profile)
            stored = undo_cv(plan_key, deps=deps, profile_id=profile.profile_id)
            pdf_path.write_bytes(stored.pdf)
            typer.echo(f"wrote {pdf_path}  (restored version {stored.version})")
            return

        assert target is not None and move is not None
        revision = Revision.parse(target, move, term)
        assert_fonts_available()
        evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
        deps = build_deps(settings, fake=fake, run=run)
        current_cv(plan_key, deps=deps, profile_id=profile.profile_id)
        pdf_path = _pdf_path(out, out_dir, plan_key, settings, profile)
        revised = revise_cv(plan_key, revision, profile=profile, evidence=evidence, deps=deps)
    except ValidationError as exc:
        raise abort(str(exc.errors()[0]["msg"]).removeprefix("Value error, ")) from exc
    except user_errors as exc:
        raise abort(str(exc)) from exc

    pdf_path.write_bytes(revised.pdf)
    from_cache = ", from cache" if revised.reused else ""
    typer.echo(f"wrote {pdf_path}  (version {revised.version}{from_cache})")
