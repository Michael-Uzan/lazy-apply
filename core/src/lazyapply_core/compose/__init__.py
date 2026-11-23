"""Phase 2: turning a GENERATE verdict into a one-page PDF CV.

The rule here mirrors Phase 1's. Phase 1: retrieval decides candidacy, the
model decides sufficiency, code owns the verdict. Phase 2: the model writes
prose, code owns the facts and the layout.
"""

from __future__ import annotations

from lazyapply_core.compose.base import Composer, CompositionError
from lazyapply_core.config import Settings
from lazyapply_core.telemetry import Run

__all__ = ["build_composer"]


def build_composer(settings: Settings, *, fake: bool = False, run: Run | None = None) -> Composer:
    """The only place the fake/real choice is made.

    Task 21 adds the Claude branch. Until then ``--fake`` is the only path,
    and anything else says so here rather than failing somewhere less
    legible.
    """
    if not fake:
        raise CompositionError("only --fake is implemented so far (ClaudeComposer arrives next)")

    from lazyapply_core.compose.fake import FakeComposer

    return FakeComposer()
