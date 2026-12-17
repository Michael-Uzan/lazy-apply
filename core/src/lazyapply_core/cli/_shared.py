"""Options and helpers shared across command groups."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from lazyapply_core.config import Settings, load_settings
from lazyapply_core.home import HomeError, prepare_private
from lazyapply_core.telemetry import Run

DataDir = Annotated[
    Path | None,
    typer.Option(
        "--data-dir",
        help="Directory holding evidence/, profile.json and roles/. Defaults to the home folder.",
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


InMemory = Annotated[
    bool,
    typer.Option("--in-memory", help="Use an in-process vector store instead of Qdrant."),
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


def settings_for(data_dir: Path | None, cache_dir: Path | None = None) -> Settings:
    """Resolve both path overrides onto settings, once per command.

    After this, ``settings.cache_dir`` is authoritative -- nothing downstream
    takes a separate cache path.
    """
    return load_settings(data_dir, cache_dir)


def abort(message: str) -> typer.Exit:
    """Report a user-facing failure without a traceback.

    A malformed evidence file is a mistake to fix, not a crash to debug.
    """
    typer.secho(f"error: {message}", fg=typer.colors.RED, err=False)
    return typer.Exit(code=1)
