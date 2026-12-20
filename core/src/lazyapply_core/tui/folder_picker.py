"""Finder's "Choose folder" window, for the output folder.

A terminal has no file window of its own. The alternatives were a folder tree
inside the screen, or completing a typed path; the owner chose the window a Mac
user already knows. ``osascript`` opens it with no new dependency. Elsewhere,
and wherever the window cannot open (over SSH), the field is typed into.

The folder to start in is passed as an argument, never written into the script:
a quote in a folder name would be read as AppleScript.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

_SCRIPT = (
    "on run argv",
    "activate",  # or the window opens behind the terminal
    'set chosen to choose folder with prompt "Where should finished CVs go?" '
    "default location (POSIX file (item 1 of argv))",
    "return POSIX path of chosen",
    "end run",
)


def available() -> bool:
    return sys.platform == "darwin" and shutil.which("osascript") is not None


def choose_folder(start: Path, *, run: Callable[..., Any] = subprocess.run) -> str | None:
    """The folder chosen in the window, or None if it was cancelled or did not open.

    Blocks until the user answers, so it is called off the app's thread.
    """
    there = next(path for path in (start, *start.parents) if path.is_dir())
    command = ["osascript"]
    for line in _SCRIPT:
        command += ["-e", line]
    try:
        done = run([*command, str(there)], capture_output=True, text=True, check=False)
    except OSError:
        return None
    printed = done.stdout.removesuffix("\n")
    if done.returncode != 0 or not printed:
        return None

    return str(Path(printed))
