"""Vector store layer: one protocol, two implementations.

`build_store` is the only place that decides which one exists. What it returns
may be empty; `ingest.pipeline.open_store` returns one that is ready to search.
"""

from __future__ import annotations

from lazyapply_core.config import Settings
from lazyapply_core.store.base import VectorStore
from lazyapply_core.store.memory import InMemoryStore


def build_store(settings: Settings) -> VectorStore:
    """The server at ``qdrant_url``, or a new, empty in-memory store.

    New on every call. One store used to be shared by the whole process, which
    would go on serving evidence that had been edited since.
    """
    if not settings.qdrant_url:
        return InMemoryStore(
            collection=settings.collection_version, alias=settings.collection_alias
        )

    from qdrant_client import QdrantClient

    from lazyapply_core.store.qdrant import QdrantStore

    return QdrantStore(
        client=QdrantClient(url=settings.qdrant_url),
        collection=settings.collection_version,
        alias=settings.collection_alias,
    )


__all__ = ["InMemoryStore", "VectorStore", "build_store"]
