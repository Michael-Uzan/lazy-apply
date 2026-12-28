"""`lazyapply profile` — the profiles there are, and the hard facts in one.

Everything ``show`` prints is injected verbatim into prompts. Seeing it exactly
as the model will is the point of the command.
"""

from __future__ import annotations

import typer

from lazyapply_core.cli._shared import DataDir, ProfileName, abort, settings_for
from lazyapply_core.domain import Profile
from lazyapply_core.home import (
    HomeError,
    default_profile,
    existing_profiles,
    set_default_profile,
)
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.profile import load_profile, profile_version

app = typer.Typer(
    help="List profiles, set the default, inspect the hard facts.", no_args_is_help=True
)


@app.command("show")
def show(data_dir: DataDir = None, profile_name: ProfileName = None) -> None:
    """Print the validated profile and its version."""
    settings = settings_for(data_dir, profile_name)

    try:
        profile = load_profile(settings.profile_path)
    except ParseError as exc:
        raise abort(str(exc)) from exc

    _print(profile)
    # Cached fit reports are keyed on this; surfacing it makes a stale cache
    # diagnosable instead of mysterious.
    typer.echo(f"\nversion   {profile_version(profile)}")


@app.command("list")
def list_profiles() -> None:
    """List the profiles in the home folder. ``*`` marks the default."""
    try:
        names = existing_profiles()
    except HomeError as exc:
        raise abort(str(exc)) from exc

    default = default_profile()
    for name in names:
        typer.echo(f"{'*' if name == default else ' '} {name}")


@app.command("use")
def use(name: str) -> None:
    """Make a profile the one used when ``--profile`` is not given."""
    try:
        set_default_profile(name)
    except HomeError as exc:
        raise abort(str(exc)) from exc

    typer.echo(f"default   {name}")


def _print(profile: Profile) -> None:
    typer.echo(f"{profile.name} — {profile.headline}")
    contact = " · ".join(part for part in (profile.location, profile.email) if part)
    typer.echo(contact)

    for link in profile.links:
        typer.echo(f"  {link.label:<10} {link.url}")

    if profile.education:
        typer.echo("\neducation")
        for item in profile.education:
            honours = f", {item.honours}" if item.honours else ""
            typer.echo(f"  {item.graduated}  {item.degree}{honours}, {item.institution}")

    if profile.positions:
        typer.echo("\npositions")
        for job in profile.positions:
            typer.echo(f"  {job.start} to {job.end:<8}  {job.title}, {job.company}")

    if profile.stack:
        typer.echo(f"\nstack     {', '.join(profile.stack)}")
