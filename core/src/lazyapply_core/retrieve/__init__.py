"""Retrieval layer: role text in, scored evidence out.

`build_extractor` is the only place that decides whether requirements come
from Claude or from a canned fake.
"""

from __future__ import annotations

from typing import Any

from lazyapply_core.config import Settings
from lazyapply_core.models import resolve
from lazyapply_core.retrieve.base import ExtractionError, Extractor
from lazyapply_core.retrieve.requirements import extract_role
from lazyapply_core.telemetry import Run


def build_extractor(
    settings: Settings,
    *,
    fake: bool = False,
    run: Run | None = None,
    client: Any | None = None,
) -> Extractor:
    """``client`` is called in place of the one the settings choose."""
    if fake:
        from lazyapply_core.retrieve.fake import canned_extractor

        return canned_extractor()

    from lazyapply_core.llm import build_client
    from lazyapply_core.retrieve.claude import ClaudeExtractor

    context = run or Run.off()
    return ClaudeExtractor(
        client=client if client is not None else build_client(settings),
        model=resolve(settings.extraction_model),
        telemetry=context.telemetry,
        command=context.command,
        run=context.id,
    )


__all__ = ["ExtractionError", "Extractor", "build_extractor", "extract_role"]
