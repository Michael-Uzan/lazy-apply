"""The session the terminal UI starts with, whether or not everything is there.

The command built it in place, and a missing key ended it in one error line. That is right for
``fit`` and wrong here: ``init`` writes an empty ``VOYAGE_API_KEY=``, so a new user met the error
before the one program that could tell them what to do about it.

Two things are let through, and only these. A missing key gives clients that refuse when used. A
provider that does not answer, because the key is refused or there is no network, leaves the
stories saved and not in use, with its own sentence as the reason. A file that cannot be read
still stops the start: the user has to fix it by hand, and the line names it.
"""

from __future__ import annotations

from dataclasses import replace

from lazyapply_core.applications import profile_folder
from lazyapply_core.config import Settings
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.ingest.loader import load_evidence_if_any
from lazyapply_core.ingest.pipeline import open_store
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.jobs.store import JobStore
from lazyapply_core.service import build_deps
from lazyapply_core.store import StoreError
from lazyapply_core.telemetry import Run
from lazyapply_core.tui.session import Opener, Session, reason_to_wait
from lazyapply_core.tui.tabs.needs import needs_of


def start_session(
    settings: Settings, *, fake: bool, run: Run, top_k: int, opener: Opener
) -> Session:
    """Everything the app needs, built from the files as they are now.

    Raises:
        ParseError and the other ``USER_ERRORS``: the profile or an evidence file cannot be
            loaded, or the output folder cannot be named.
    """
    profile = load_profile(settings.profile_path)
    evidence = load_evidence_if_any(settings.evidence_dir)
    needs = needs_of(settings, fake=fake)
    deps = build_deps(settings, fake=fake, run=run, search=False, absent_ok=True)
    waiting = ""
    in_use = evidence
    if evidence:
        try:
            store = open_store(settings, embedder=deps.embedder, fake=fake)
        except (EmbeddingError, StoreError) as exc:
            in_use = {}
            waiting = reason_to_wait(exc, needs)
        else:
            deps = replace(deps, store=store)

    return Session(
        settings=settings,
        profile=profile,
        evidence=in_use,
        deps=deps,
        jobs=JobStore(settings.jobs_dir),
        out_dir=profile_folder(settings, profile.profile_id),
        top_k=top_k,
        opener=opener,
        needs=needs,
        saved_stories=len(evidence),
        waiting=waiting,
    )
