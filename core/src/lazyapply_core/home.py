"""Where everything the user owns lives: ``~/LazyApply``, or ``LAZYAPPLY_HOME``.

Every path used to hang off the repository root. That is fine in a clone and
wrong once installed: the root is then inside uv's tool folder, and an upgrade
may delete the evidence, the key and every finished CV with it. So this module
is the one place that knows the folder, and ``config.py`` takes its path
defaults from here.

The location is an environment variable and not a ``Settings`` field, for two
reasons. Settings reads ``.env``, which lives inside the folder being looked
for; and pydantic-settings would fill a field called ``home`` from ``$HOME``.
It is read on every call rather than once at import, so a test can move it.

The folder holds contact details and an API key, so it is created readable by
its owner only, whichever command happens to write to it first.

It also answers which profile a command works on. One person is presented
differently for different kinds of role, so there are several, and using the
wrong one sends out the wrong CV. Hence no guessing: a default that names a
missing folder stops the command, even when a single profile is left to fall
back to. Names are looked up among the folders that exist and never joined
into a path, so no name can reach outside ``profiles/``.
"""

from __future__ import annotations

import os
from pathlib import Path

from lazyapply_core.atomic import write_text_atomic

HOME_VARIABLE = "LAZYAPPLY_HOME"
"""Moves the home folder. Blank counts as unset: ``Path("")`` is the working
directory, which is never what an empty variable meant."""

DEFAULT_HOME = "~/LazyApply"
"""Visible, not a dotfolder: the user edits the evidence inside it by hand."""

PRIVATE_FOLDER_MODE = 0o700
"""Owner only. The folder holds contact details, postings and a key."""


class HomeError(ValueError):
    """The home folder cannot be used as asked. The message is for the user."""


def home_dir() -> Path:
    """The home folder, absolute, whether or not it exists."""
    configured = os.environ.get(HOME_VARIABLE, "")
    chosen = configured if configured.strip() else DEFAULT_HOME

    return Path(os.path.abspath(os.path.expanduser(chosen)))


def env_file() -> Path:
    """The file settings and keys are read from."""
    return home_dir() / ".env"


def settings_file() -> Path:
    """The file the settings screen saves to. Beside ``.env`` and never in it."""
    return home_dir() / "settings.json"


def shown(path: Path) -> str:
    """``path`` as a message prints it, with the user's own folder as ``~``."""
    try:
        return f"~/{path.relative_to(Path.home())}"
    except ValueError:
        return str(path)


def prepare_private(path: Path) -> None:
    """Make sure the home exists and is private, before writing under ``path``.

    Does nothing for a path outside the home. An existing home keeps the mode
    it has: the user may have opened it on purpose.

    Raises:
        HomeError: if the home cannot be created, is not a folder, or is not
            writable.
    """
    home = home_dir()
    if not Path(os.path.abspath(path)).is_relative_to(home):
        return

    try:
        home.mkdir(mode=PRIVATE_FOLDER_MODE, parents=True, exist_ok=True)
    except OSError as exc:
        raise HomeError(f"cannot write to {shown(home)}") from exc

    if not os.access(home, os.W_OK | os.X_OK):
        raise HomeError(f"cannot write to {shown(home)}")


def require_writable(folder: Path) -> None:
    """Make sure ``folder`` can be written to, or created. Creates nothing.

    For a folder the user chose, which may be on a drive that is not plugged
    in. A link to one counts as existing, though what it points at does not:
    looking past it to the parent would call the folder one that can be made.

    Raises:
        HomeError: if it, or its nearest existing parent, is not a folder
            that can be written to.
    """
    nearest = folder
    while not os.path.lexists(nearest) and nearest != nearest.parent:
        nearest = nearest.parent

    if not os.path.isdir(nearest) or not os.access(nearest, os.W_OK | os.X_OK):
        raise HomeError(f"cannot write to {shown(folder)}")


def open_to_others() -> bool:
    """Whether another account on the machine can look inside the home."""
    home = home_dir()

    return home.is_dir() and bool(home.stat().st_mode & 0o077)


def profiles_dir() -> Path:
    """The folder holding one folder per profile."""
    return home_dir() / "profiles"


def profile_names() -> tuple[str, ...]:
    """Every profile's folder name, sorted. Empty when there is no home.

    Hidden folders are skipped: a copy that was cut off leaves one.
    """
    folder = profiles_dir()
    if not folder.is_dir():
        return ()
    names = (
        entry.name
        for entry in folder.iterdir()
        if entry.is_dir() and not entry.name.startswith(".")
    )

    return tuple(sorted(names))


def existing_profiles() -> tuple[str, ...]:
    """``profile_names``, for a command that cannot go on without one.

    Raises:
        HomeError: if ``init`` has not been run, or there are no profiles.
    """
    if not profiles_dir().is_dir():
        raise HomeError(f"no home folder at {shown(home_dir())}; run `lazyapply init` first")
    names = profile_names()
    if not names:
        raise HomeError(f"no profiles in {shown(profiles_dir())}; run `lazyapply init` first")

    return names


def default_profile() -> str | None:
    """The profile used when none is named, or ``None`` if that is undecided.

    What ``default-profile`` says, even when no such folder exists: the caller
    has to report that. With no such file, the only profile there is.
    """
    stored = _default_file()
    named = stored.read_text(errors="replace").strip() if stored.is_file() else ""
    if named:
        return named
    names = profile_names()

    return names[0] if len(names) == 1 else None


def set_default_profile(name: str) -> None:
    """Make ``name`` the default.

    Raises:
        HomeError: if there is no such profile, or the home is not writable.
            The stored default is then unchanged.
    """
    _require(name, existing_profiles())
    prepare_private(_default_file())
    write_text_atomic(_default_file(), f"{name}\n")


def choose_profile(name: str | None) -> Path:
    """The folder of the profile called ``name``, or of the default one.

    Raises:
        HomeError: if there is no home or no profile, ``name`` or the default
            does not exist, or there are several and no default.
    """
    names = existing_profiles()
    if name is not None:
        _require(name, names)
        return profiles_dir() / name

    default = default_profile()
    if default is None:
        raise HomeError(
            f"several profiles and no default: {', '.join(names)}. "
            "Pass --profile, or run `lazyapply profile use <name>`"
        )
    if default not in names:
        raise HomeError(
            f"default-profile names {default!r}, which does not exist; "
            f"there are: {', '.join(names)}"
        )

    return profiles_dir() / default


def _default_file() -> Path:
    """A file of its own, so no command ever edits the one holding the key."""
    return home_dir() / "default-profile"


def _require(name: str, names: tuple[str, ...]) -> None:
    if name not in names:
        raise HomeError(f"no profile named {name!r}; there are: {', '.join(names)}")
