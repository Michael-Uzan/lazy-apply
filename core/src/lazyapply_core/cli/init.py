"""``lazyapply init``: make the home folder, then say what is still missing.

The order is the design. The renderer is checked first, because on Apple
Silicon its first import relaunches the process: after the questions, that
would throw the answers away. Then every question is asked before any file is
made, so giving up halfway leaves nothing a second run would take for done.

It is also the command to run when something is wrong, so running it again asks
nothing, creates only what is missing and repeats the checks. That is why there
is no separate ``doctor``.

The Voyage key is never asked for: typed here, it would end up in a terminal
recording. The report names the file it goes in.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from lazyapply_core import checks
from lazyapply_core.cli import _terminal
from lazyapply_core.cli._shared import abort
from lazyapply_core.config import BadSettings, load_settings
from lazyapply_core.domain import Profile
from lazyapply_core.home import (
    HomeError,
    default_profile,
    env_file,
    home_dir,
    open_to_others,
    prepare_private,
    profiles_dir,
    shown,
)
from lazyapply_core.scaffold import SAMPLE_PROFILE, create_missing, own_profiles

DEFAULT_NAME = "main"
"""Offered for the profile's name, the one question a newcomer cannot answer:
they have not met the idea of several profiles yet."""

_QUESTIONS = (
    ("profile_id", "--profile", "Profile name"),
    ("name", "--full-name", "Full name"),
    ("email", "--email", "Email"),
    ("headline", "--headline", "Headline"),
)
"""Each field of a new profile that is asked for, with its option and its prompt.
Location is not here: it is optional, so it is an option only."""

_OPTIONS = {field: option for field, option, _ in _QUESTIONS} | {"location": "--location"}
"""Every field's option, for naming it in a refusal."""

NewProfile = Annotated[
    str | None,
    typer.Option("--profile", help="Name of the profile to create.", show_default=False),
]
FullName = Annotated[
    str | None, typer.Option("--full-name", help="Your name, as the CV prints it.")
]
Email = Annotated[str | None, typer.Option("--email", help="Printed on the CV.")]
Location = Annotated[
    str | None,
    typer.Option(
        "--location", help="Where you live. Not printed; used for relocation and permit lines."
    ),
]
Headline = Annotated[
    str | None, typer.Option("--headline", help="Your title, such as 'Senior Engineer'.")
]


def init(
    profile_name: NewProfile = None,
    full_name: FullName = None,
    email: Email = None,
    location: Location = None,
    headline: Headline = None,
) -> None:
    """Create the home folder and a profile, and check what is missing."""
    renderer = checks.renderer_check()

    facts = {"name": full_name, "email": email, "location": location, "headline": headline}
    given = {
        field: _checked_option(field, value)
        for field, value in {"profile_id": profile_name, **facts}.items()
        if value is not None
    }
    try:
        if home_dir().exists():
            prepare_private(home_dir())
        profile = _ask(given) if _wants_profile(given.get("profile_id")) else None
        created = create_missing(profile)
    except HomeError as exc:
        raise abort(str(exc)) from exc

    _print_created(created)
    if profile is None and given.keys() & facts.keys():
        typer.echo("not used  the facts given: init never changes a profile; edit its profile.json")
    if created:
        typer.echo("")
    _print_checks(renderer)
    _print_privacy()
    if created:
        _print_next(profile)


def _wants_profile(name: str | None) -> bool:
    """A named profile that does not exist yet, or the user's first one."""
    own = own_profiles()

    return name not in own if name is not None else not own


def _ask(given: dict[str, str]) -> Profile:
    """The new profile's facts, asking for each one not already given."""
    facts = dict(given)
    if any(field not in facts for field, _, _ in _QUESTIONS):
        _terminal.repair(_terminal.STDIN)
    for field, _, question in _QUESTIONS:
        if field not in facts:
            facts[field] = typer.prompt(
                question,
                default=DEFAULT_NAME if field == "profile_id" else None,
                value_proc=_answer_checker(field),
            )

    return Profile.model_validate(facts)


def _answer_checker(field: str) -> Callable[[str], str]:
    """Checks one answer. ``BadParameter`` makes the prompt ask again."""

    def check(answer: str) -> str:
        problem = _problem(field, answer)
        if problem is not None:
            raise typer.BadParameter(problem)

        return answer.strip()

    return check


def _checked_option(field: str, value: str) -> str:
    """One option's value. A script cannot be asked again, so this stops."""
    problem = _problem(field, value)
    if problem is not None:
        raise abort(f"{_OPTIONS[field]}: {problem}")

    return value.strip()


def _problem(field: str, value: str) -> str | None:
    """What is wrong with one fact, or ``None``.

    Asks ``Profile`` itself, with the other fields left out and their errors
    ignored, so no rule about a profile is written a second time here.
    """
    value = value.strip()
    if not value:
        return "cannot be empty"
    if field == "profile_id" and value == SAMPLE_PROFILE:
        return f"{SAMPLE_PROFILE} is the sample's name; choose another"
    try:
        Profile.model_validate({field: value})
    except ValidationError as exc:
        found = next((error["msg"] for error in exc.errors() if error["loc"] == (field,)), None)
        if found is not None and field == "profile_id":
            return "use lowercase letters, digits and single hyphens, such as full-stack"
        return found

    return None


def _print_created(created: tuple[Path, ...]) -> None:
    notes = {
        profiles_dir() / SAMPLE_PROFILE: "a fictional sample to try and copy from",
        home_dir() / "EVIDENCE.md": "how to write evidence",
        env_file(): "add your Voyage key",
    }
    names = {path: f"{shown(path)}/" if path.is_dir() else shown(path) for path in created}
    width = max((len(names[path]) for path in created if path in notes), default=0)
    for path in created:
        line = f"{names[path]:<{width}}   ({notes[path]})" if path in notes else names[path]
        typer.echo(f"created   {line}")


def _print_checks(renderer: checks.Check) -> None:
    try:
        settings = load_settings()
    except BadSettings as exc:
        raise abort(str(exc)) from exc

    for check in (checks.model_check(settings), renderer, checks.key_check(settings)):
        typer.echo(f"{'ok' if check.ok else 'missing':<10}{check.text}")


def _print_privacy() -> None:
    """An existing home keeps its mode, which may be on purpose. It holds
    contact details, so the user is told rather than overruled."""
    if open_to_others():
        home = shown(home_dir())
        typer.echo(f"{'open':<10}other accounts can look inside {home}: run `chmod 700 {home}`")


def _print_next(profile: Profile | None) -> None:
    if profile is not None:
        name = profile.profile_id
    else:
        own, default = own_profiles(), default_profile()
        name = default if default in own else own[0]

    typer.echo(f"\nNext: write evidence in profiles/{name}/evidence/ as EVIDENCE.md describes,")
    typer.echo("or try the sample:")
    typer.echo(f"  lazyapply tui --profile {SAMPLE_PROFILE} --fake --top-k 5")
