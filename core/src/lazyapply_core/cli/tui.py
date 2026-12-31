"""``lazyapply tui``: build the session once, then hand over to Textual.

A command like the others -- options, loading, one call -- so the TUI is a
caller of the same service. Jobs left ``running`` by a process that died are
put back in the queue by the app itself, before its queue first looks.

The PDF renderer loads here, before the app takes the terminal. On Apple
Silicon its first import relaunches the process (``_dyld_bootstrap``); left to
the first render, that happened inside the queue's worker, so the app replaced
itself in the middle of a job and the job ran, and was paid for, twice.
"""

from __future__ import annotations

from typing import Annotated

import typer

from lazyapply_core.applications import profile_folder
from lazyapply_core.cli._shared import (
    CacheDir,
    DataDir,
    Fake,
    NoTelemetry,
    ProfileName,
    abort,
    run_for,
    settings_for,
)
from lazyapply_core.home import prepare_private
from lazyapply_core.ingest.loader import load_evidence_if_any
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.jobs.store import JobStore
from lazyapply_core.service import USER_ERRORS, build_deps

TopK = Annotated[
    int | None,
    typer.Option("--top-k", help="Candidates retrieved per requirement. Default: settings."),
]


def tui(
    data_dir: DataDir = None,
    profile_name: ProfileName = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    top_k: TopK = None,
    no_telemetry: NoTelemetry = False,
) -> None:
    """Open the dashboard: paste postings, review and export CVs."""
    from lazyapply_core.compose.render.weasy import FontUnavailableError, assert_fonts_available
    from lazyapply_core.tui.app import LazyApplyApp
    from lazyapply_core.tui.opener import SystemOpener
    from lazyapply_core.tui.session import Session

    settings = settings_for(data_dir, profile_name, cache_dir)
    run = run_for("tui", settings, no_telemetry=no_telemetry)
    user_errors: tuple[type[Exception], ...] = (*USER_ERRORS, FontUnavailableError)
    try:
        prepare_private(settings.jobs_dir)
        assert_fonts_available()
        profile = load_profile(settings.profile_path)
        out_dir = profile_folder(settings, profile.profile_id)
        # A new user has none yet: the app opens on the profile screen, and
        # nothing is embedded or opened over zero evidence.
        evidence = load_evidence_if_any(settings.evidence_dir)
        deps = build_deps(settings, fake=fake, run=run, search=bool(evidence))
    except user_errors as exc:
        raise abort(str(exc)) from exc

    session = Session(
        settings=settings,
        profile=profile,
        evidence=evidence,
        deps=deps,
        jobs=JobStore(settings.jobs_dir),
        out_dir=out_dir,
        top_k=top_k or settings.top_k,
        opener=SystemOpener(),
    )
    app = LazyApplyApp(session)
    app.run()
    if app.return_code:
        raise typer.Exit(app.return_code)
