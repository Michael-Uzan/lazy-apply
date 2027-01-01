"""The polish stage: an owner's plain answers about one story, turned into prose and checked.

``build_polisher`` is the only place that decides whether a draft comes from Claude or from the
fake.
"""

from __future__ import annotations

from typing import Any

from lazyapply_core.config import Settings
from lazyapply_core.models import resolve
from lazyapply_core.polish.base import Polisher, PolishError
from lazyapply_core.telemetry import Run


def build_polisher(
    settings: Settings,
    *,
    fake: bool = False,
    run: Run | None = None,
    client: Any | None = None,
) -> Polisher:
    """``client`` is called in place of the one the settings choose."""
    if fake:
        from lazyapply_core.polish.fake import FakePolisher

        return FakePolisher()

    from lazyapply_core.llm import build_client
    from lazyapply_core.polish.claude import ClaudePolisher

    context = run or Run.off()

    return ClaudePolisher(
        client=client if client is not None else build_client(settings),
        model=resolve(settings.polish_model),
        telemetry=context.telemetry,
        command=context.command,
        run=context.id,
    )


__all__ = ["PolishError", "Polisher", "build_polisher"]
