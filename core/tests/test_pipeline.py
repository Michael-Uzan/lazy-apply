"""The ingest pipeline: markdown on disk to vectors in a store."""

import shutil
from pathlib import Path

import pytest

from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.embed.cache import CachedEmbedder
from lazyapply_core.embed.fake import FakeEmbedder
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.pipeline import ingest, open_store
from lazyapply_core.store.memory import InMemoryStore

EXAMPLE = REPO_ROOT / "data/example"


@pytest.fixture
def store() -> InMemoryStore:
    return InMemoryStore(collection="evidence_v1", alias="evidence")


@pytest.fixture
def embedder(tmp_path: Path) -> CachedEmbedder:
    return CachedEmbedder(FakeEmbedder(dimensions=512), cache_dir=tmp_path)


@pytest.fixture
def settings():
    return load_settings(EXAMPLE)


class TestFirstRun:
    def test_reports_every_block(self, settings, embedder, store) -> None:
        assert ingest(settings, embedder=embedder, store=store).blocks == 8

    def test_embeds_everything(self, settings, embedder, store) -> None:
        assert ingest(settings, embedder=embedder, store=store).embedded == 8

    def test_stores_everything(self, settings, embedder, store) -> None:
        ingest(settings, embedder=embedder, store=store)
        assert store.count(profile_id="dana-levi") == 8

    def test_creates_the_collection(self, settings, embedder, store) -> None:
        """Ingest must work against an empty store with no manual setup."""
        ingest(settings, embedder=embedder, store=store)
        assert store.count() > 0


class TestSecondRun:
    def test_embeds_nothing_new(self, settings, embedder, store) -> None:
        ingest(settings, embedder=embedder, store=store)
        assert ingest(settings, embedder=embedder, store=store).embedded == 0

    def test_does_not_duplicate(self, settings, embedder, store) -> None:
        ingest(settings, embedder=embedder, store=store)
        ingest(settings, embedder=embedder, store=store)
        assert store.count(profile_id="dana-levi") == 8

    def test_reports_cache_hits(self, settings, embedder, store) -> None:
        ingest(settings, embedder=embedder, store=store)
        assert ingest(settings, embedder=embedder, store=store).cached == 8


class TestSearchable:
    def test_stored_evidence_is_retrievable(self, settings, embedder, store) -> None:
        ingest(settings, embedder=embedder, store=store)
        query = embedder.embed_query(
            "Orchid Labs — Internal search over research documents\n"
            "tags: python, search, elasticsearch, relevance\n"
        )
        hits = store.search(query, limit=6, profile_id="dana-levi")
        assert len(hits) == 6
        assert all(h.evidence.evidence_id.startswith("ev_") for h in hits)


class TestReplacesTheProfile:
    def _copy(self, tmp_path: Path):
        data = tmp_path / "data"
        shutil.copytree(EXAMPLE, data, ignore=shutil.ignore_patterns("cache"))
        return load_settings(data)

    def test_ingest_removes_evidence_that_left_the_files(self, tmp_path, embedder, store) -> None:
        """Catches an upsert-only ingest: a block deleted from the markdown
        would stay searchable forever, the cause of the stale-employer failure."""
        settings = self._copy(tmp_path)
        ingest(settings, embedder=embedder, store=store)
        (settings.evidence_dir / "orchid.md").unlink()
        remaining = ingest(settings, embedder=embedder, store=store).blocks
        assert store.count(profile_id="dana-levi") == remaining < 8

    def test_failed_embedding_keeps_the_existing_points(self, tmp_path, embedder, store) -> None:
        """Catches delete-before-embed: a provider outage mid-ingest would
        leave the profile with no evidence at all."""
        settings = self._copy(tmp_path)
        ingest(settings, embedder=embedder, store=store)
        (settings.evidence_dir / "orchid.md").unlink()

        class Failing:
            dimensions = 512

            def missing(self, texts):
                return list(texts)

            def embed_documents(self, texts):
                raise EmbeddingError("provider down")

        with pytest.raises(EmbeddingError):
            ingest(settings, embedder=Failing(), store=store)  # type: ignore[arg-type]
        assert store.count(profile_id="dana-levi") == 8

    def test_ingest_with_no_blocks_clears_the_profile(
        self, tmp_path, embedder, store, monkeypatch
    ) -> None:
        """Catches an early return on empty input, which would leave every
        old point in place. The loader refuses an empty directory, so a wrong
        --data-dir cannot reach this; the pipeline is pinned directly."""
        settings = self._copy(tmp_path)
        ingest(settings, embedder=embedder, store=store)
        monkeypatch.setattr("lazyapply_core.ingest.pipeline.load_evidence_dir", lambda _: ())
        ingest(settings, embedder=embedder, store=store)
        assert store.count(profile_id="dana-levi") == 0

    def test_two_profiles_ingested_into_one_store_stay_apart(self, embedder, store) -> None:
        """Catches a store or ingest that lets one profile's evidence answer
        another profile's search."""
        demo = REPO_ROOT / "data/demo"
        if not demo.is_dir():
            pytest.skip("data/demo is local-only and absent here")
        ingest(load_settings(EXAMPLE), embedder=embedder, store=store)
        ingest(load_settings(demo), embedder=embedder, store=store)
        query = embedder.embed_query("backend engineer")
        for data_dir, profile_id in ((EXAMPLE, "dana-levi"), (demo, "avi-shalev")):
            own = {path.name for path in (data_dir / "evidence").glob("*.md")}
            hits = store.search(query, limit=20, profile_id=profile_id)
            assert hits
            assert {h.evidence.source_file for h in hits} <= own


class TestOpenStore:
    def test_without_a_url_the_store_is_in_memory_and_full(self, settings, embedder) -> None:
        """Catches handing back an empty store: every search would find nothing
        and every posting would read as a poor fit, with no error anywhere."""
        opened = open_store(settings, embedder=embedder, fake=True)

        assert isinstance(opened, InMemoryStore)
        assert opened.count(profile_id="dana-levi") == len(load_evidence_dir(settings.evidence_dir))

    def test_with_a_url_nothing_is_ingested_on_start(
        self, settings, embedder, store, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Catches filling the server on every command: it deletes and rewrites
        the profile's points, under a command that only meant to read them."""
        monkeypatch.setattr("lazyapply_core.ingest.pipeline.build_store", lambda *_, **__: store)
        server = settings.model_copy(update={"qdrant_url": "http://localhost:6333"})

        assert open_store(server, embedder=embedder, fake=False) is store
        assert store.count() == 0
