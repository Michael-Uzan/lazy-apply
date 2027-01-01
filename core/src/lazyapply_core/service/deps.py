"""The pipeline's collaborators, built once.

``fit``, ``plan`` and ``cv`` each rebuilt the embedder, the store, the
extractor and the evaluator by hand, and the CV evals did it a fourth time.
The copies drifted: one passed ``profile_id_for(settings)`` where another
passed ``profile.profile_id``. The service functions take a ``Deps`` instead,
so a test or the API injects fakes by constructing one, and the CLI's
``--fake`` flag is read in exactly one place.

``Deps`` holds built objects, not ``Settings``. A caller that has no
settings -- an API request for someone else's profile -- can still call the
service.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from lazyapply_core.compose import build_composer
from lazyapply_core.compose.base import Composer, CompositionError
from lazyapply_core.compose.cache import (
    BulletCache,
    ProjectRankCache,
    RevisionCache,
    TitleCache,
)
from lazyapply_core.compose.store import CvStore
from lazyapply_core.config import CvLimits, Settings, Thresholds
from lazyapply_core.embed import build_embedder
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.embed.cache import CachedEmbedder
from lazyapply_core.evaluate import CitationError, EvaluationError, build_evaluator
from lazyapply_core.evaluate.base import Evaluator
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.pipeline import open_store
from lazyapply_core.llm import build_client, no_key
from lazyapply_core.llm.refusing import RefusingClient
from lazyapply_core.polish import PolishError, build_polisher
from lazyapply_core.polish.base import Polisher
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
    PolishError,
    ValueError,
)
"""Failures that are a mistake for the user to fix -- bad evidence, an unknown
employer, a spend cap -- rather than a bug. A caller turns them into one line
of text. Anything not in this tuple is a crash worth a traceback."""


@dataclass(frozen=True)
class Deps:
    """Everything the service functions call out to."""

    client: Any | None
    """What answers the four stages' calls to Claude. ``None`` with the fakes."""

    embedder: CachedEmbedder
    store: VectorStore
    extractor: Extractor
    evaluator: Evaluator
    composer: Composer
    polisher: Polisher
    thresholds: Thresholds
    limits: CvLimits
    roles_cache: Path
    bullets: BulletCache
    cvs: CvStore
    titles: TitleCache
    ranks: ProjectRankCache
    revisions: RevisionCache
    run: Run

    fake: bool
    """True when no provider is called. The fake composer makes no request, so
    there is nothing for a cache to save and no hit to log, and the fake
    extractor's answer is never stored."""


def build_deps(
    settings: Settings, *, fake: bool, run: Run, search: bool = True, absent_ok: bool = False
) -> Deps:
    """Build every collaborator from settings, with a store ready to search.

    ``search=False`` is for a command that never searches. Filling a store
    reads all the evidence and may embed it, so undoing a revision would fail
    on a half-written block, or with no network.

    ``absent_ok=True`` is for the terminal UI, which opens without a key to
    show how to get one: a client whose key is missing then refuses when it is
    used, in the sentence it would have refused with here.
    """
    embedder = build_embedder(settings, fake=fake, run=run, absent_ok=absent_ok)
    reason = no_key(settings) if absent_ok and not fake else None
    client: Any | None = None
    if not fake:
        client = RefusingClient(reason) if reason is not None else build_client(settings)
    if search:
        store = open_store(settings, embedder=embedder, fake=fake)
    else:
        store = build_store(settings, fake=fake)

    return Deps(
        client=client,
        embedder=embedder,
        store=store,
        extractor=build_extractor(settings, fake=fake, run=run, client=client),
        evaluator=build_evaluator(settings, fake=fake, run=run, client=client),
        composer=build_composer(settings, fake=fake, run=run, client=client),
        polisher=build_polisher(settings, fake=fake, run=run, client=client),
        thresholds=settings.thresholds,
        limits=settings.limits,
        roles_cache=settings.roles_cache,
        bullets=BulletCache(settings.bullets_cache),
        cvs=CvStore(settings.cvs_cache),
        titles=TitleCache(settings.titles_cache),
        ranks=ProjectRankCache(settings.project_ranks_cache),
        revisions=RevisionCache(settings.revisions_cache),
        run=run,
        fake=fake,
    )


def with_models(deps: Deps, settings: Settings) -> Deps:
    """``deps`` with the four stages asking the models ``settings`` names.

    The client stays: a backend or a key edited meanwhile takes a restart. So do the store and
    the embedder, which no Claude model touches. The fakes ask nobody, so they stay as well.
    """
    if deps.fake:
        return deps

    run, client = deps.run, deps.client

    return replace(
        deps,
        extractor=build_extractor(settings, run=run, client=client),
        evaluator=build_evaluator(settings, run=run, client=client),
        composer=build_composer(settings, run=run, client=client),
        polisher=build_polisher(settings, run=run, client=client),
    )
