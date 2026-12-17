"""Qdrant-backed vector store.

The only module that knows Qdrant exists. Two choices here are worth naming:

- Points are keyed by a UUID derived from ``(profile_id, evidence_id)``, so
  re-running ingest replaces rather than duplicates, and two profiles may use
  the same evidence id (``ev_northwind__graphql`` is only unique within one).
  One collection holds every profile; ``profile_id`` is an indexed payload
  field and every read, count and delete filters on it.
- Reads and writes go through an alias, never the collection name. A reindex
  is a pointer swap: ``ensure_collection`` repoints the alias when
  ``collection_version`` moves, instead of leaving it on the old collection.

Every method reports a server that is down, empty or unwilling as a
``StoreError``. The server is the user's to start, so a stack trace through the
HTTP client is the wrong answer to "Docker is not running".
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from lazyapply_core.domain import Evidence, ScoredEvidence
from lazyapply_core.embed.base import Vector
from lazyapply_core.store.base import StoreError, clamp_score

#: Fixed namespace so evidence_id -> point id is stable across machines and runs.
_NAMESPACE = uuid.UUID("6f1d8b3a-6a1e-4f9f-9c3f-2b5f1a0d7e42")


def point_id(profile_id: str, evidence_id: str) -> str:
    """Deterministic point id. Qdrant accepts UUIDs or integers, not slugs."""
    return str(uuid.uuid5(_NAMESPACE, f"{profile_id}/{evidence_id}"))


_NOT_FOUND = 404
"""What the server answers for a collection that was never created."""


@contextmanager
def _as_store_error() -> Iterator[None]:
    """Turn a failed request into one sentence.

    Names the variable and not its value: the URL may carry a password.
    """
    try:
        yield
    except ResponseHandlingException as exc:
        raise StoreError(
            "cannot reach the Qdrant server at QDRANT_URL; "
            "start it, or remove QDRANT_URL to search in memory"
        ) from exc
    except UnexpectedResponse as exc:
        if exc.status_code == _NOT_FOUND:
            raise StoreError(
                "the Qdrant server holds no evidence yet; run `lazyapply ingest` first"
            ) from exc
        raise StoreError(f"the Qdrant server refused a request: HTTP {exc.status_code}") from exc


class QdrantStore:
    def __init__(self, *, client: QdrantClient, collection: str, alias: str) -> None:
        self._client = client
        self._collection = collection
        self._alias = alias

    @_as_store_error()
    def ensure_collection(self, *, dimensions: int) -> None:
        if not self._client.collection_exists(self._collection):
            self._client.create_collection(
                collection_name=self._collection,
                vectors_config=models.VectorParams(
                    size=dimensions, distance=models.Distance.COSINE
                ),
            )
            # Indexed payload fields can be filtered on without a full scan.
            for field in ("tags", "company", "source_file", "profile_id"):
                self._client.create_payload_index(
                    collection_name=self._collection,
                    field_name=field,
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )

        self._point_alias_at_collection()

    def _point_alias_at_collection(self) -> None:
        """Create the alias, or swap it in one call when it targets another
        collection. A second run finds it already right and changes nothing."""
        current = next(
            (
                a.collection_name
                for a in self._client.get_aliases().aliases
                if a.alias_name == self._alias
            ),
            None,
        )
        if current == self._collection:
            return
        operations: list[models.AliasOperations] = []
        if current is not None:
            operations.append(
                models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=self._alias))
            )
        operations.append(
            models.CreateAliasOperation(
                create_alias=models.CreateAlias(
                    collection_name=self._collection, alias_name=self._alias
                )
            )
        )
        self._client.update_collection_aliases(change_aliases_operations=operations)

    @_as_store_error()
    def upsert(
        self, evidence: Sequence[Evidence], vectors: Sequence[Vector], *, profile_id: str
    ) -> None:
        points = [
            models.PointStruct(
                id=point_id(profile_id, item.evidence_id),
                vector=list(vector),
                payload={**item.model_dump(mode="json"), "profile_id": profile_id},
            )
            for item, vector in zip(evidence, vectors, strict=True)
        ]
        if points:
            self._client.upsert(collection_name=self._alias, points=points, wait=True)

    @_as_store_error()
    def search(self, vector: Vector, *, limit: int, profile_id: str) -> tuple[ScoredEvidence, ...]:
        hits = self._client.query_points(
            collection_name=self._alias,
            query=list(vector),
            query_filter=_profile_filter(profile_id),
            limit=limit,
            with_payload=True,
        ).points
        return tuple(
            ScoredEvidence(evidence=_to_evidence(hit.payload), score=clamp_score(hit.score))
            for hit in hits
        )

    @_as_store_error()
    def delete_profile(self, *, profile_id: str) -> None:
        self._client.delete(
            collection_name=self._alias,
            points_selector=models.FilterSelector(filter=_profile_filter(profile_id)),
            wait=True,
        )

    @_as_store_error()
    def count(self, *, profile_id: str | None = None) -> int:
        query_filter = None if profile_id is None else _profile_filter(profile_id)
        return self._client.count(
            collection_name=self._alias, count_filter=query_filter, exact=True
        ).count

    @_as_store_error()
    def drop(self) -> None:
        if self._client.collection_exists(self._collection):
            self._client.delete_collection(self._collection)


def _profile_filter(profile_id: str) -> models.Filter:
    return models.Filter(
        must=[models.FieldCondition(key="profile_id", match=models.MatchValue(value=profile_id))]
    )


def _to_evidence(payload: dict[str, Any] | None) -> Evidence:
    if payload is None:
        raise ValueError("Qdrant returned a point with no payload")
    return Evidence.model_validate(payload)
