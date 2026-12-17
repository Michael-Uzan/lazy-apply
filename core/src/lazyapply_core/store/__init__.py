"""Vector store layer: one protocol, two implementations.

`build_store` is the only place that decides which one exists. What it returns
may be empty; `ingest.pipeline.open_store` returns one that is ready to search.
"""

from __future__ import annotations

from lazyapply_core.config import Settings
from lazyapply_core.store.base import StoreError, VectorStore
from lazyapply_core.store.memory import InMemoryStore


def uses_server(settings: Settings, *, fake: bool) -> bool:
    """Whether evidence is searched on a Qdrant server.

    Never with ``--fake``, whatever the settings say. The fake's vectors are
    hashes: compared with real ones they find noise, and ``ingest --fake``
    would replace the real ones with them.
    """
    return bool(settings.qdrant_url) and not fake


def build_store(settings: Settings, *, fake: bool) -> VectorStore:
    """The server at ``qdrant_url``, or a new, empty in-memory store.

    New on every call. One store used to be shared by the whole process, which
    would go on serving evidence that had been edited since.
    """
    if not uses_server(settings, fake=fake):
        return InMemoryStore(
            collection=settings.collection_version, alias=settings.collection_alias
        )

    from qdrant_client import QdrantClient

    from lazyapply_core.store.qdrant import QdrantStore

    return QdrantStore(
        # The version check runs on construction and warns, in lines of its own,
        # about the same unreachable server the first request reports.
        client=QdrantClient(url=settings.qdrant_url, check_compatibility=False),
        collection=settings.collection_version,
        alias=settings.collection_alias,
    )


__all__ = ["InMemoryStore", "StoreError", "VectorStore", "build_store", "uses_server"]
