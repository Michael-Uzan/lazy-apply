"""The ingest pipeline.

    evidence/*.md -> parse -> compose -> embed (cache-aware) -> replace the profile's points

Idempotent end to end: unchanged evidence costs no embedding call and creates
no duplicate point. Running it is always safe.

It *replaces* the profile's points rather than adding to them. An upsert-only
ingest left a deleted block searchable forever, which is how a stale employer
reached a CV. Embedding runs first and the delete only after it succeeds, so a
provider outage mid-ingest leaves the old points in place.
"""

from __future__ import annotations

from dataclasses import dataclass

from lazyapply_core.config import Settings
from lazyapply_core.embed.cache import CachedEmbedder
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import profile_id_for
from lazyapply_core.store.base import VectorStore


@dataclass(frozen=True)
class IngestResult:
    blocks: int
    """Evidence blocks parsed."""

    embedded: int
    """Blocks sent to the provider. Zero on an unchanged re-run."""

    cached: int
    """Blocks served from the embedding cache."""


def ingest(settings: Settings, *, embedder: CachedEmbedder, store: VectorStore) -> IngestResult:
    evidence = load_evidence_dir(settings.evidence_dir)
    texts = [ev.composed_text for ev in evidence]

    # Counted before embedding, since the cache fills as a side effect of it.
    missing = embedder.missing(texts)

    profile_id = profile_id_for(settings)

    store.ensure_collection(dimensions=embedder.dimensions)
    vectors = embedder.embed_documents(texts) if texts else []
    store.delete_profile(profile_id=profile_id)
    store.upsert(evidence, vectors, profile_id=profile_id)

    return IngestResult(
        blocks=len(evidence),
        embedded=len(missing),
        cached=len(texts) - len(missing),
    )
