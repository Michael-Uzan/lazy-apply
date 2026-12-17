"""The stages a fit check and a CV run go through, for a caller to show.

On the Claude Code backend a CV takes about a minute, and the TUI runs it in
the background while the owner does something else. A spinner says only that
something is happening; the stage says what, and whether it is stuck. The CLI
needs none of it, so the callback defaults to doing nothing.

Stages, not counts: judging is one model call for the whole posting, not one
per requirement, so there is no "3 of 12" to report. The compose stages come
from the graph announcing each node, so the nodes themselves stay untouched.
One enum here makes the TUI's wording a single table.

Standard library only: this is ``domain/``.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum


class Stage(StrEnum):
    """Where a running job is. Announced before the work it names."""

    EXTRACTING = "extracting"
    RETRIEVING = "retrieving"
    JUDGING = "judging"
    PLANNING = "planning"
    WRITING = "writing"
    VERIFYING = "verifying"
    FITTING = "fitting"
    SAVING = "saving"
    EXPORTING = "exporting"


Progress = Callable[[Stage], None]
"""Called with each stage as it starts. Must be quick and must not raise."""


def no_progress(stage: Stage) -> None:
    """The default: report nothing."""
