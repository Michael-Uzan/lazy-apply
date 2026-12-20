"""Options and helpers shared across command groups."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from lazyapply_core.config import BadSettings, Settings, load_settings
from lazyapply_core.home import HomeError, choose_profile, prepare_private
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.profile import require_matching_id
from lazyapply_core.telemetry import Run

DataDir = Annotated[
    Path | None,
    typer.Option(
        "--data-dir",
        help="Use the profile in this folder (profile.json, evidence/) instead of a named one.",
        show_default=False,
    ),
]

ProfileName = Annotated[
    str | None,
    typer.Option(
        "--profile",
        help="Which profile in the home folder to use. See `lazyapply profile list`.",
        show_default=False,
    ),
]

CacheDir = Annotated[
    Path | None,
    typer.Option(
        "--cache-dir",
        help="Where everything derived is cached. Defaults to .cache/ in the home folder.",
        show_default=False,
    ),
]

Fake = Annotated[
    bool,
    typer.Option("--fake", help="Use the fake embedder: no API key, no network, no cost."),
]


NoTelemetry = Annotated[
    bool,
    typer.Option("--no-telemetry", help="Do not record this run in the usage log."),
]


def current_month() -> str:
    """This month as ``YYYY-MM``. The only clock read behind the position
    cutoff, kept at the command line so everything under ``compose`` stays
    reproducible."""
    return datetime.now(UTC).strftime("%Y-%m")


def run_for(command: str, settings: Settings, *, no_telemetry: bool = False) -> Run:
    """Telemetry context for one command invocation.

    One id per invocation, shared by every provider call it makes -- that is
    what lets `lazyapply cost` report what a command costs rather than what a
    single API call costs.

    Also the point where a home folder is first created: every command that
    writes comes through here before it does.
    """
    try:
        prepare_private(settings.cache_dir)
    except HomeError as exc:
        raise abort(str(exc)) from exc

    return Run.for_command(command, settings, enabled=not no_telemetry)


def settings_for(
    data_dir: Path | None,
    profile_name: str | None,
    cache_dir: Path | None = None,
    *,
    saved: Mapping[str, Any] | None = None,
) -> Settings:
    """Settings pointed at one profile's folder, once per command.

    ``--data-dir`` is used as given. Otherwise the profile comes from the home
    folder, and its folder has to carry its id. After this
    ``settings.data_dir`` and ``settings.cache_dir`` are authoritative --
    nothing downstream takes a separate path.

    ``saved`` stands in for ``settings.json``, as in ``load_settings``.
    """
    if data_dir is not None and profile_name is not None:
        raise abort("pass --profile or --data-dir, not both")

    if data_dir is None:
        try:
            data_dir = choose_profile(profile_name)
            require_matching_id(data_dir)
        except (HomeError, ParseError) as exc:
            raise abort(str(exc)) from exc

    try:
        return load_settings(data_dir, cache_dir, saved=saved)
    except BadSettings as exc:
        raise abort(str(exc)) from exc


def abort(message: str) -> typer.Exit:
    """Report a user-facing failure without a traceback.

    A malformed evidence file is a mistake to fix, not a crash to debug.
    """
    typer.secho(f"error: {message}", fg=typer.colors.RED, err=False)
    return typer.Exit(code=1)
