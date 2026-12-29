"""What a machine needs before a real run, each found or missing in one line.

``init`` prints these, so a newcomer learns what is missing while setting up
and not from a failure halfway through the first posting. Nothing here calls a
model or sends a request: "claude found" means it is on the PATH, and a missing
login is reported by the first run that needs it.

A check never raises for what it looks for, and never shows a key.
"""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stdout
from dataclasses import dataclass

from lazyapply_core.config import Settings
from lazyapply_core.home import env_file, shown

NO_CLAUDE = "claude: install Claude Code from https://claude.com/claude-code"
"""How to supply ``claude`` when it is not there."""


@dataclass(frozen=True)
class Check:
    ok: bool

    text: str
    """What was found, or what is missing and how to get it."""


def renderer_check() -> Check:
    """Whether a CV can be rendered: WeasyPrint, its libraries and the font.

    On Apple Silicon the import may relaunch the process, so call this before
    asking the user anything. WeasyPrint prints a banner of its own when its
    libraries are missing; the line returned here replaces it.
    """
    try:
        with redirect_stdout(io.StringIO()):
            from lazyapply_core.compose.render.weasy import (
                FontUnavailableError,
                assert_fonts_available,
            )
    except RuntimeError:
        return Check(False, "PDF renderer: run `brew install pango gdk-pixbuf libffi`")

    try:
        assert_fonts_available()
    except FontUnavailableError:
        return Check(False, "Arial: install the font, which the CV layout is measured in")

    return Check(True, "PDF renderer and Arial")


def model_check(settings: Settings) -> Check:
    """Whether the chosen backend can be called."""
    if settings.model_backend == "api":
        return _key("ANTHROPIC_API_KEY", settings.anthropic_api_key)

    return claude_check()


def claude_check() -> Check:
    """Whether Claude Code is on the PATH."""
    if shutil.which("claude") is None:
        return Check(False, NO_CLAUDE)

    return Check(True, "claude found")


def key_check(settings: Settings) -> Check:
    """Whether there is a key for searching evidence."""
    return _key("VOYAGE_API_KEY", settings.voyage_api_key)


def key_missing(variable: str) -> str:
    """How to supply a key that is not there."""
    return f"{variable}: add it to {shown(env_file())}"


def _key(variable: str, value: str) -> Check:
    if not value.strip():
        return Check(False, key_missing(variable))

    return Check(True, variable)
