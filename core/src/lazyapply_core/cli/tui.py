"""``lazyapply tui``: build the session once, then hand over to Textual.

A command like the others -- options, loading, one call -- so the TUI is a
caller of the same service. Jobs left ``running`` by a process that died are
put back in the queue before the first screen draws (spec, "Jobs on disk").
"""

from __future__ import annotations

from typing import Annotated

import typer

from lazyapply_core.cli._shared import (
    CacheDir,
    DataDir,
    Fake,
    InMemory,
    NoTelemetry,
    abort,
    run_for,
    settings_for,
)
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.jobs.store import JobStore
from lazyapply_core.service import USER_ERRORS, build_deps

TopK = Annotated[
    int | None,
    typer.Option("--top-k", help="Candidates retrieved per requirement. Default: settings."),
]


def tui(
    data_dir: DataDir = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    in_memory: InMemory = False,
    top_k: TopK = None,
    no_telemetry: NoTelemetry = False,
) -> None:
    """Open the dashboard: paste postings, review and export CVs."""
    from lazyapply_core.tui.app import LazyApplyApp
    from lazyapply_core.tui.opener import SystemOpener
    from lazyapply_core.tui.session import Session

    settings = settings_for(data_dir, cache_dir)
    run = run_for("tui", settings, no_telemetry=no_telemetry)
    try:
        profile = load_profile(settings.profile_path)
        evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
        deps = build_deps(settings, fake=fake, in_memory=in_memory, run=run)
    except USER_ERRORS as exc:
        raise abort(str(exc)) from exc

    jobs = JobStore(settings.jobs_dir)
    jobs.requeue_running(profile.profile_id)
    session = Session(
        settings=settings,
        profile=profile,
        evidence=evidence,
        deps=deps,
        jobs=jobs,
        top_k=top_k or settings.top_k,
        opener=SystemOpener(),
    )
    LazyApplyApp(session).run()
