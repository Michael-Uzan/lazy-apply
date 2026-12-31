"""``lazyapply tui``: build the session once, then hand over to Textual.

A command like the others -- options, loading, one call -- so the TUI is a
caller of the same service. Jobs left ``running`` by a process that died are
put back in the queue by the app itself, before its queue first looks.

Unlike the others it starts without a key (``tui/start.py``): the app is where
a new user learns how to get one.

The PDF renderer loads here, before the app takes the terminal. On Apple
Silicon its first import relaunches the process (``_dyld_bootstrap``); left to
the first render, that happened inside the queue's worker, so the app replaced
itself in the middle of a job and the job ran, and was paid for, twice.
"""

from __future__ import annotations

from typing import Annotated

import typer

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
from lazyapply_core.service import USER_ERRORS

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
    from lazyapply_core.tui.start import start_session

    settings = settings_for(data_dir, profile_name, cache_dir)
    run = run_for("tui", settings, no_telemetry=no_telemetry)
    user_errors: tuple[type[Exception], ...] = (*USER_ERRORS, FontUnavailableError)
    try:
        prepare_private(settings.jobs_dir)
        assert_fonts_available()
        session = start_session(
            settings,
            fake=fake,
            run=run,
            top_k=top_k or settings.top_k,
            opener=SystemOpener(),
        )
    except user_errors as exc:
        raise abort(str(exc)) from exc

    app = LazyApplyApp(session)
    app.run()
    if app.return_code:
        raise typer.Exit(app.return_code)
