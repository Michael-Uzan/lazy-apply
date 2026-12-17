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
"""

from __future__ import annotations

import os
from pathlib import Path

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
