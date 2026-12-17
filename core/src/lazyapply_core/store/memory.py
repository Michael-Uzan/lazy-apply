"""In-memory vector store.

The default store, and the one the tests use. It satisfies the same contract
test as QdrantStore — brute-force cosine instead of HNSW, which is exact, and
instant over the few dozen blocks one profile holds. It dies with the process,
so it is filled at start, from the embedding cache.
"""

from __future__ import annotations

from collections.abc import Sequence

from lazyapply_core.domain import Evidence, ScoredEvidence
from lazyapply_core.embed.base import Vector
from lazyapply_core.store.base import clamp_score


class InMemoryStore:
    def __init__(self, *, collection: str, alias: str) -> None:
        self.collection = collection
        self.alias = alias
        self._points: dict[tuple[str, str], tuple[Evidence, Vector]] = {}
        self._dimensions: int | None = None

    def ensure_collection(self, *, dimensions: int) -> None:
        self._dimensions = dimensions

    def upsert(
        self, evidence: Sequence[Evidence], vectors: Sequence[Vector], *, profile_id: str
    ) -> None:
        for item, vector in zip(evidence, vectors, strict=True):
            # Keyed by profile and evidence id, so a re-upsert replaces and a
            # second profile reusing an id does not overwrite the first.
            self._points[(profile_id, item.evidence_id)] = (item, vector)

    def search(self, vector: Vector, *, limit: int, profile_id: str) -> tuple[ScoredEvidence, ...]:
        scored = [
            ScoredEvidence(evidence=item, score=clamp_score(_cosine(vector, stored)))
            for (owner, _), (item, stored) in self._points.items()
            if owner == profile_id
        ]
        scored.sort(key=lambda s: s.score, reverse=True)
        return tuple(scored[:limit])

    def delete_profile(self, *, profile_id: str) -> None:
        for key in [key for key in self._points if key[0] == profile_id]:
            del self._points[key]

    def count(self, *, profile_id: str | None = None) -> int:
        if profile_id is None:
            return len(self._points)
        return sum(1 for owner, _ in self._points if owner == profile_id)

    def drop(self) -> None:
        self._points.clear()


def _cosine(a: Vector, b: Vector) -> float:
    """Dot product. Both sides are unit vectors, so this is cosine similarity."""
    return sum(x * y for x, y in zip(a, b, strict=True))
