"""Everything a screen needs, built once per ``lazyapply tui`` run.

Loaded objects, not paths, for the reason ``service/`` takes them: a screen
calls the service and the queue, and neither should reload a profile per
keypress. The ``Opener`` is the one thing a screen does to the world outside
the terminal -- open a PDF, its folder, a link -- so it is a protocol, and a
test records the calls instead of launching Preview.

Settings changed while the app runs give a new session through ``retuned``,
not a rebuilt one: the evidence is loaded and embedded once per run, and a
change to a threshold or a model is no reason to do it again. So only what a
setting decides is replaced, and every other object is the same one. The
stages that ask Claude were left out of that once, so a changed model would
have shown on the screen and answered nothing until a restart.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol

from textual.screen import Screen

from lazyapply_core.applications import profile_folder
from lazyapply_core.config import Settings
from lazyapply_core.domain import Evidence, Job, Profile
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.jobs.store import JobStore
from lazyapply_core.models import chosen
from lazyapply_core.service import Deps, with_models
from lazyapply_core.tui.tabs.needs import ALL_THERE, Needs, rechecked


class Opener(Protocol):
    def open(self, path: Path) -> None:
        """Open a file in its default application."""

    def reveal(self, path: Path) -> None:
        """Show a file in its folder."""

    def url(self, url: str) -> None:
        """Open a link in the browser."""


@dataclass(frozen=True)
class Session:
    settings: Settings
    profile: Profile
    evidence: dict[str, Evidence]
    deps: Deps
    jobs: JobStore

    out_dir: Path
    """This profile's folder under ``out/``, from the settings. It may not
    be writable just now: a quick job and an export check that themselves.
    Not ``settings.out_dir``, which holds every profile's."""

    top_k: int
    opener: Opener

    needs: Needs = ALL_THERE
    """What the clients in ``deps`` were built without. Not reread from the settings: a key
    added to ``.env`` while the app runs is not in the clients."""

    saved_stories: int = 0
    """How many stories the files hold, for when none is in use yet."""

    waiting: str = ""
    """Why the stories as saved are not in use: the error's own sentence. Older ones may be, in
    ``evidence``. Empty when the saved ones are in use, and when the only reason is a missing
    key, which ``needs`` already says."""


def needs_now(session: Session) -> Needs:
    """What the clients lack now. ``claude`` may have been installed since; a key takes a
    restart, and the fakes never lack anything."""
    return session.needs if session.deps.fake else rechecked(session.needs)


def reason_to_wait(error: Exception, needs: Needs) -> str:
    """``Session.waiting`` for stories that could not be made searchable."""
    only_the_key = isinstance(error, EmbeddingError) and not needs.voyage_key

    return "" if only_the_key else str(error)


def retuned(session: Session, settings: Settings) -> Session:
    """``session`` with ``settings`` in force: the thresholds, the limits,
    the models and the output folder, and ``claude`` looked for again. Nothing is
    reloaded, and the folder is not looked at, so a missing drive cannot hold the
    other settings back. The stages are built again only when a model changed.
    """
    out_dir = profile_folder(settings, session.profile.profile_id)
    deps = replace(session.deps, thresholds=settings.thresholds, limits=settings.limits)
    if chosen(settings) != chosen(session.settings):
        deps = with_models(deps, settings)

    return replace(session, settings=settings, deps=deps, out_dir=out_dir, needs=needs_now(session))


def open_posting(screen: Screen[None], job: Job, opener: Opener) -> None:
    """``l`` on any screen: the posting's link in the browser, or say there is none."""
    if job.url is None:
        screen.notify("no link was saved with this posting")
        return
    opener.url(job.url)
