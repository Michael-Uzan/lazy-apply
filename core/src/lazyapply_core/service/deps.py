"""The pipeline's collaborators, built once.

``fit``, ``plan`` and ``cv`` each rebuilt the embedder, the store, the
extractor and the evaluator by hand, and the CV evals did it a fourth time.
The copies drifted: one passed ``profile_id_for(settings)`` where another
passed ``profile.profile_id``. The service functions take a ``Deps`` instead,
so a test or the API injects fakes by constructing one, and the CLI's
``--fake`` and ``--in-memory`` flags are read in exactly one place.

``Deps`` holds built objects, not ``Settings``. A caller that has no
settings -- an API request for someone else's profile -- can still call the
service.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from lazyapply_core.compose import build_composer
from lazyapply_core.compose.base import Composer, CompositionError
from lazyapply_core.compose.cache import (
    BulletCache,
    ProjectRankCache,
    RevisionCache,
    TitleCache,
)
from lazyapply_core.compose.store import CvStore
from lazyapply_core.config import Settings, Thresholds
from lazyapply_core.embed import build_embedder
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.embed.cache import CachedEmbedder
from lazyapply_core.evaluate import CitationError, EvaluationError, build_evaluator
from lazyapply_core.evaluate.base import Evaluator
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.pipeline import ingest as run_ingest
from lazyapply_core.ingest.profile import profile_id_for
from lazyapply_core.retrieve import ExtractionError, build_extractor
from lazyapply_core.retrieve.base import Extractor
from lazyapply_core.store import build_store
from lazyapply_core.store.base import VectorStore
from lazyapply_core.telemetry import Run

USER_ERRORS: tuple[type[Exception], ...] = (
    ParseError,
    ExtractionError,
    EmbeddingError,
    EvaluationError,
    CitationError,
    CompositionError,
    ValueError,
)
"""Failures that are a mistake for the user to fix -- bad evidence, an unknown
employer, a spend cap -- rather than a bug. A caller turns them into one line
of text. Anything not in this tuple is a crash worth a traceback."""


@dataclass(frozen=True)
class Deps:
    """Everything the service functions call out to."""

    embedder: CachedEmbedder
    store: VectorStore
    extractor: Extractor
    evaluator: Evaluator
    composer: Composer
    thresholds: Thresholds
    roles_cache: Path
    bullets: BulletCache
    cvs: CvStore
    titles: TitleCache
    ranks: ProjectRankCache
    revisions: RevisionCache
    run: Run

    fake: bool
    """True when no provider is called. The fake composer makes no request, so
    there is nothing for a cache to save and no hit to log."""


def build_deps(settings: Settings, *, fake: bool, in_memory: bool, run: Run) -> Deps:
    """Build every collaborator from settings.

    With ``in_memory``, ingests the profile's evidence first when the store
    holds none of it: the store dies with the process, so a command that did
    not ingest would search nothing.
    """
    embedder = build_embedder(settings, fake=fake, run=run)
    store = build_store(settings, in_memory=in_memory)
    if in_memory and store.count(profile_id=profile_id_for(settings)) == 0:
        run_ingest(settings, embedder=embedder, store=store)

    return Deps(
        embedder=embedder,
        store=store,
        extractor=build_extractor(settings, fake=fake, run=run),
        evaluator=build_evaluator(settings, fake=fake, run=run),
        composer=build_composer(settings, fake=fake, run=run),
        thresholds=settings.thresholds,
        roles_cache=settings.roles_cache,
        bullets=BulletCache(settings.bullets_cache),
        cvs=CvStore(settings.cvs_cache),
        titles=TitleCache(settings.titles_cache),
        ranks=ProjectRankCache(settings.project_ranks_cache),
        revisions=RevisionCache(settings.revisions_cache),
        run=run,
        fake=fake,
    )
