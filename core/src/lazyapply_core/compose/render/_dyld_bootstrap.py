"""Load WeasyPrint's native libraries on Apple Silicon, without an export.

``brew install pango gdk-pixbuf libffi`` puts those libraries in
``/opt/homebrew/lib``, which the dynamic loader does not search by default.
``import weasyprint`` then fails with an ``OSError`` naming
``libgobject-2.0-0`` (one of several bare filenames its cffi bindings try to
``dlopen``) as missing.

The usual advice is ``export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib``.
That cannot be done from inside Python: dyld reads that variable once, at
process start, so assigning ``os.environ`` after the interpreter is already
running changes nothing -- verified empirically on this machine, a dlopen of
the exact same bare name still fails right after the assignment. The only
in-process fix is to relaunch the process with the variable set, which is
what ``import_weasyprint`` below does, once, so neither ``lazyapply
cv --preview`` nor ``uv run pytest`` needs the user to export anything.

Timing matters for the relaunch to be *reliable*, which is why this module is
also registered as a ``pytest11`` entry point (see ``pyproject.toml``) rather
than only imported from ``weasy.py`` at the point of use. pytest wraps initial
conftest loading -- and collection -- in its output-capturing machinery; a
relaunch triggered after that starts inherits the capture manager's
redirected file descriptors instead of the terminal, so a failing test's
traceback is silently lost (verified: the identical relaunch run from a
conftest, or from a test module, drops all output; run this early, as a
plugin, it does not).
"""

from __future__ import annotations

import os
import sys
from typing import Any

_HOMEBREW_LIB_DIR = "/opt/homebrew/lib"
"""Where Homebrew on Apple Silicon installs shared libraries."""

_REEXEC_MARKER = "_LAZYAPPLY_WEASY_REEXEC"
"""Set on the relaunched process so a second, genuine failure doesn't loop."""


def _reexec_with_homebrew_libpath() -> None:
    """Relaunch this exact process with Homebrew's lib dir searchable.

    Returns only if there is nothing useful to add (the directory doesn't
    exist), so the caller falls through to an actionable error instead of
    looping.
    """
    if not os.path.isdir(_HOMEBREW_LIB_DIR):
        return
    os.environ[_REEXEC_MARKER] = "1"
    os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = _HOMEBREW_LIB_DIR
    os.execve(sys.executable, [sys.executable, *sys.argv], os.environ)


def import_weasyprint() -> tuple[Any, Any]:
    """Import ``weasyprint.HTML`` and ``FontConfiguration``, retrying once
    across the relaunch above if the native libraries aren't loadable yet."""
    try:
        from weasyprint import HTML
        from weasyprint.text.fonts import FontConfiguration

        return HTML, FontConfiguration
    except OSError as exc:
        if sys.platform == "darwin" and os.environ.get(_REEXEC_MARKER) != "1":
            _reexec_with_homebrew_libpath()  # process image replaced; no return
        raise RuntimeError(
            "WeasyPrint could not load its native libraries "
            "(Pango, GLib, gdk-pixbuf). Install them with:\n"
            "    brew install pango gdk-pixbuf libffi\n"
            "then re-run with:\n"
            f"    DYLD_FALLBACK_LIBRARY_PATH={_HOMEBREW_LIB_DIR} <command>"
        ) from exc
