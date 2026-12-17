"""One suite, run against every VectorStore implementation.

If the in-memory store and Qdrant both pass this, then tests written against
the fake mean something about production. The Qdrant parameter skips itself
when no server is reachable, so the suite stays runnable offline.
"""

from collections.abc import Iterator
from typing import Any

import pytest

from lazyapply_core.domain import Evidence
from lazyapply_core.embed.fake import FakeEmbedder
from lazyapply_core.store.base import VectorStore
from lazyapply_core.store.memory import InMemoryStore

DIMENSIONS = 8


def make_evidence(slug: str, text: str) -> Evidence:
    return Evidence(
        evidence_id=f"ev_test__{slug}",
        title=slug.replace("-", " "),
        body=text,
        composed_text=text,
        content_hash="0" * 16,
        company="Test Co",
        tags=("alpha", "beta"),
        source_file="test.md",
    )


@pytest.fixture(params=["memory", "qdrant"])
def store(request: pytest.FixtureRequest) -> Iterator[VectorStore]:
    if request.param == "memory":
        yield InMemoryStore(collection="t", alias="t")
        return

    qdrant = pytest.importorskip("qdrant_client")
    from lazyapply_core.store.qdrant import QdrantStore

    name = f"contract_test_{request.node.name[:20]}"
    try:
        client = qdrant.QdrantClient(url="http://localhost:6333", timeout=2)
        client.get_collections()
    except Exception:
        pytest.skip("no Qdrant on localhost:6333")

    s = QdrantStore(client=client, collection=f"{name}_v1", alias=name)
    try:
        yield s
    finally:
        s.drop()


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder(dimensions=DIMENSIONS)


PROFILE = "one"


def seed(
    store: VectorStore,
    embedder: FakeEmbedder,
    items: list[tuple[str, str]],
    *,
    profile_id: str = PROFILE,
) -> None:
    store.ensure_collection(dimensions=DIMENSIONS)
    evidence = tuple(make_evidence(slug, text) for slug, text in items)
    vectors = embedder.embed_documents([e.composed_text for e in evidence])
    store.upsert(evidence, vectors, profile_id=profile_id)


class TestLifecycle:
    def test_starts_empty(self, store: VectorStore) -> None:
        store.ensure_collection(dimensions=DIMENSIONS)
        assert store.count() == 0

    def test_ensure_collection_is_idempotent(self, store: VectorStore) -> None:
        store.ensure_collection(dimensions=DIMENSIONS)
        store.ensure_collection(dimensions=DIMENSIONS)
        assert store.count() == 0


class TestUpsert:
    def test_counts_what_was_stored(self, store: VectorStore, embedder: FakeEmbedder) -> None:
        seed(store, embedder, [("a", "alpha text"), ("b", "beta text")])
        assert store.count() == 2

    def test_reupserting_replaces_rather_than_duplicates(
        self, store: VectorStore, embedder: FakeEmbedder
    ) -> None:
        """Re-running ingest must not grow the collection."""
        seed(store, embedder, [("a", "alpha text")])
        seed(store, embedder, [("a", "alpha text")])
        assert store.count() == 1


class TestSearch:
    def test_finds_the_matching_evidence(self, store: VectorStore, embedder: FakeEmbedder) -> None:
        seed(store, embedder, [("a", "alpha text"), ("b", "beta text")])
        hits = store.search(embedder.embed_query("alpha text"), limit=1, profile_id=PROFILE)
        assert hits[0].evidence.evidence_id == "ev_test__a"

    def test_respects_the_limit(self, store: VectorStore, embedder: FakeEmbedder) -> None:
        seed(store, embedder, [("a", "a"), ("b", "b"), ("c", "c")])
        assert len(store.search(embedder.embed_query("a"), limit=2, profile_id=PROFILE)) == 2

    def test_returns_scores_in_descending_order(
        self, store: VectorStore, embedder: FakeEmbedder
    ) -> None:
        seed(store, embedder, [("a", "a"), ("b", "b"), ("c", "c")])
        scores = [
            h.score for h in store.search(embedder.embed_query("a"), limit=3, profile_id=PROFILE)
        ]
        assert scores == sorted(scores, reverse=True)

    def test_round_trips_the_full_payload(self, store: VectorStore, embedder: FakeEmbedder) -> None:
        """Search must return usable Evidence, not ids needing a second lookup."""
        seed(store, embedder, [("a", "alpha text")])
        evidence = store.search(embedder.embed_query("alpha text"), limit=1, profile_id=PROFILE)[
            0
        ].evidence
        assert evidence.company == "Test Co"
        assert evidence.tags == ("alpha", "beta")
        assert evidence.body == "alpha text"
        assert evidence.source_file == "test.md"

    def test_empty_collection_returns_nothing(
        self, store: VectorStore, embedder: FakeEmbedder
    ) -> None:
        store.ensure_collection(dimensions=DIMENSIONS)
        assert store.search(embedder.embed_query("anything"), limit=3, profile_id=PROFILE) == ()


class TestProfileScope:
    def test_search_only_returns_the_asked_profile(
        self, store: VectorStore, embedder: FakeEmbedder
    ) -> None:
        """Catches a filter applied to the wrong field, or not at all: the
        other profile's identical text would then rank first."""
        seed(store, embedder, [("a", "alpha text")], profile_id="one")
        seed(store, embedder, [("b", "alpha text")], profile_id="two")
        hits = store.search(embedder.embed_query("alpha text"), limit=5, profile_id="two")
        assert [h.evidence.evidence_id for h in hits] == ["ev_test__b"]

    def test_same_evidence_id_in_two_profiles_does_not_collide(
        self, store: VectorStore, embedder: FakeEmbedder
    ) -> None:
        """Catches a point id derived from the evidence id alone: the second
        upsert would overwrite the first profile's point."""
        seed(store, embedder, [("a", "first text")], profile_id="one")
        seed(store, embedder, [("a", "second text")], profile_id="two")
        assert store.count() == 2
        one = store.search(embedder.embed_query("first text"), limit=1, profile_id="one")
        two = store.search(embedder.embed_query("second text"), limit=1, profile_id="two")
        assert one[0].evidence.body == "first text"
        assert two[0].evidence.body == "second text"

    def test_delete_profile_removes_only_that_profile(
        self, store: VectorStore, embedder: FakeEmbedder
    ) -> None:
        """Catches a delete that clears the whole collection."""
        seed(store, embedder, [("a", "alpha")], profile_id="one")
        seed(store, embedder, [("a", "alpha")], profile_id="two")
        store.delete_profile(profile_id="one")
        assert store.count(profile_id="one") == 0
        assert store.count(profile_id="two") == 1

    def test_search_for_an_unknown_profile_is_empty(
        self, store: VectorStore, embedder: FakeEmbedder
    ) -> None:
        """Catches a search that raises, or falls back to everything, when the
        profile has never been ingested."""
        seed(store, embedder, [("a", "alpha")])
        assert store.search(embedder.embed_query("alpha"), limit=3, profile_id="nobody") == ()

    def test_count_can_be_scoped(self, store: VectorStore, embedder: FakeEmbedder) -> None:
        """Catches a count that ignores its profile argument."""
        seed(store, embedder, [("a", "alpha"), ("b", "beta")], profile_id="one")
        seed(store, embedder, [("a", "alpha")], profile_id="two")
        assert store.count(profile_id="one") == 2
        assert store.count(profile_id="two") == 1
        assert store.count() == 3


def test_a_score_rounded_past_one_is_returned_as_one_in_memory() -> None:
    """Catches a raw dot product: two unit vectors can multiply to a hair over
    one, ``ScoredEvidence`` refuses that, and the whole search fails."""
    store = InMemoryStore(collection="t", alias="t")
    store.upsert((make_evidence("a", "alpha"),), ((1.0000001, 0.0),), profile_id=PROFILE)

    (hit,) = store.search((1.0000001, 0.0), limit=1, profile_id=PROFILE)

    assert hit.score == 1.0


def test_a_score_rounded_past_one_is_returned_as_one_by_qdrant() -> None:
    """Catches clamping in one store and not the other. The score is the one
    Qdrant really returned for a vector searched against itself."""
    from types import SimpleNamespace

    from lazyapply_core.store.qdrant import QdrantStore

    payload = make_evidence("a", "alpha").model_dump(mode="json")
    found = SimpleNamespace(points=[SimpleNamespace(payload=payload, score=1.00000009)])
    client: Any = SimpleNamespace(query_points=lambda **_: found)

    (hit,) = QdrantStore(client=client, collection="t", alias="t").search(
        (1.0, 0.0), limit=1, profile_id=PROFILE
    )

    assert hit.score == 1.0


def test_ensure_collection_repoints_the_alias() -> None:
    """Catches an ensure_collection that creates the alias once and then
    leaves it on the old collection, so a version bump reads stale data."""
    qdrant = pytest.importorskip("qdrant_client")
    from lazyapply_core.store.qdrant import QdrantStore

    try:
        client = qdrant.QdrantClient(url="http://localhost:6333", timeout=2)
        client.get_collections()
    except Exception:
        pytest.skip("no Qdrant on localhost:6333")

    alias = "contract_test_repoint"
    old = QdrantStore(client=client, collection=f"{alias}_v1", alias=alias)
    new = QdrantStore(client=client, collection=f"{alias}_v2", alias=alias)
    try:
        old.ensure_collection(dimensions=DIMENSIONS)
        new.ensure_collection(dimensions=DIMENSIONS)
        assert _alias_target(client, alias) == f"{alias}_v2"
        new.ensure_collection(dimensions=DIMENSIONS)
        assert _alias_target(client, alias) == f"{alias}_v2"
    finally:
        old.drop()
        new.drop()


def _alias_target(client: Any, alias: str) -> str | None:
    for item in client.get_aliases().aliases:
        if item.alias_name == alias:
            return str(item.collection_name)
    return None
