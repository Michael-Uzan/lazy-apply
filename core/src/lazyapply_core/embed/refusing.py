"""An embedder for a start with no key: it says so when it is used, not when it is built.

``VoyageEmbedder`` refuses an empty key at once, which is right for a command: it would fail
anyway, later and further from the cause. The terminal UI is the one place that has work to do
without a key, showing the user how to get one, so it asks for this instead
(``build_embedder(absent_ok=True)``).

It stands behind the cache like the real one, so stories embedded earlier can still be loaded.
"""

from __future__ import annotations

from collections.abc import Sequence

from lazyapply_core.embed.base import EmbeddingError, Vector


class RefusingEmbedder:
    """An ``Embedder`` whose every call raises ``EmbeddingError(reason)``."""

    def __init__(self, *, model: str, dimensions: int, reason: str) -> None:
        self._model = model
        self._dimensions = dimensions
        self._reason = reason

    @property
    def model(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed_documents(self, texts: Sequence[str]) -> tuple[Vector, ...]:
        raise EmbeddingError(self._reason)

    def embed_query(self, text: str) -> Vector:
        raise EmbeddingError(self._reason)

    def embed_queries(self, texts: Sequence[str]) -> tuple[Vector, ...]:
        raise EmbeddingError(self._reason)
