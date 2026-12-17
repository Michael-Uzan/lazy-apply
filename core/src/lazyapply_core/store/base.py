"""The vector store seam.

Retrieval depends on this Protocol, never on Qdrant. One contract test suite
runs against every implementation, so a test written against the in-memory
store says something true about production.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from lazyapply_core.domain import Evidence, ScoredEvidence
from lazyapply_core.embed.base import Vector


class StoreError(ValueError):
    """The store cannot answer. The message is for the user.

    A ``ValueError``, like ``HomeError``, because every command already turns
    one into a single line.
    """


class VectorStore(Protocol):
    def ensure_collection(self, *, dimensions: int) -> None:
        """Create the collection and alias if absent. Must be idempotent —
        it runs at the start of every ingest."""

    def upsert(
        self, evidence: Sequence[Evidence], vectors: Sequence[Vector], *, profile_id: str
    ) -> None:
        """Store evidence under one profile, replacing any existing entry with
        the same ``(profile_id, evidence_id)``. Re-running ingest must not
        duplicate, and two profiles may reuse an evidence id without colliding."""

    def search(self, vector: Vector, *, limit: int, profile_id: str) -> tuple[ScoredEvidence, ...]:
        """Nearest neighbours within one profile, highest score first, with
        full payloads. An unknown profile yields nothing rather than raising."""

    def delete_profile(self, *, profile_id: str) -> None:
        """Remove every point of one profile and leave the others alone."""

    def count(self, *, profile_id: str | None = None) -> int:
        """Number of stored points; ``None`` counts every profile."""

    def drop(self) -> None:
        """Delete the collection. Tests and reindexing only."""


def clamp_score(score: float) -> float:
    """``score``, at most 1.0.

    Two unit vectors can multiply to a hair over one, and ``ScoredEvidence``
    rightly refuses a similarity above it: a rounding error would otherwise
    fail the whole search.
    """
    return min(score, 1.0)
