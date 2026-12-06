"""Phase 2: turning a GENERATE verdict into a one-page PDF CV.

The rule here mirrors Phase 1's. Phase 1: retrieval decides candidacy, the
model decides sufficiency, code owns the verdict. Phase 2: the model writes
prose, code owns the facts and the layout.
"""

from __future__ import annotations

from lazyapply_core.compose.base import Composer
from lazyapply_core.config import Settings
from lazyapply_core.telemetry import Run

__all__ = ["build_composer"]


def build_composer(settings: Settings, *, fake: bool = False, run: Run | None = None) -> Composer:
    """The only place the fake/real choice is made.

    ``settings.composition_model``, not ``judgment_model``: the key that will
    identify a cached set of bullets folds in the composer's model, and the
    two settings coincide today only by having the same default.

    Both imports are local. ``FakeComposer`` so the offline path never loads
    the SDK, and ``ClaudeComposer`` for the same reason in reverse -- importing
    it at module scope would put ``anthropic`` on the import path of every
    command that merely mentions composition.
    """
    if fake:
        from lazyapply_core.compose.fake import FakeComposer

        return FakeComposer()

    from lazyapply_core.compose.claude import ClaudeComposer

    context = run or Run.off("cv")
    return ClaudeComposer(
        api_key=settings.anthropic_api_key,
        model=settings.composition_model,
        max_retries=settings.max_retries,
        request_timeout_s=settings.request_timeout_s,
        telemetry=context.telemetry,
        command=context.command,
        run=context.id,
    )
