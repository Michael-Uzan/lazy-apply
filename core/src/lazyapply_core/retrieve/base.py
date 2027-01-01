"""The extraction seam."""

from __future__ import annotations

from typing import Protocol

from lazyapply_core.retrieve.schema import ExtractedRole


class ExtractionError(Exception):
    """Extraction failed, or returned something unusable.

    Covers both provider faults (rate limits, outages) and results that
    validate as JSON but make no sense as a role -- no requirements at all,
    duplicate ids, nothing marked must-have.
    """


class Extractor(Protocol):
    @property
    def cache_tag(self) -> str:
        """The kind of model that reads, for the name of a stored result; ``""`` for the one
        whose results carry none. See ``models.reading_tag``."""

    def extract(self, role_text: str) -> ExtractedRole:
        """Turn a job posting into structured requirements."""

    def reused(self, role_text: str, result: ExtractedRole) -> None:
        """Note that a stored result stood in for a call to ``extract``."""
