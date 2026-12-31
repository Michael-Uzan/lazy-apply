"""A save on Facts or Evidence reaches the running app, from the next posting on.

Slice 1 said "used from the next launch", and that was the wrong place to leave
it: the owner adds a story, then pastes a posting it should have answered, and
has to quit first. The session is loaded objects, so the answer is a new session
-- the profile and evidence reread, the store rebuilt -- handed over the way a
retuned one is (``LazyApplyApp.on_settings_changed``). Nothing else is rebuilt:
``dataclasses.replace(deps, store=...)`` keeps the embedder, so its content-hash
cache makes every unchanged story free and only the edited one is embedded.

``reloaded`` runs on a background thread and touches no widget. A posting
already running keeps the evidence dict it started with, because a Session is
frozen and the queue reads it once per job. With a Qdrant server the reload
re-ingests into the existing store instead of building one; ingest deletes the
profile's points before it upserts, so a posting running then may briefly see
none. In memory it keeps its own store and sees nothing.

The evidence dict and the in-memory store come from two reads of the folder, so a
file saved between them leaves the two apart; the digest taken at the request no
longer matches, and the next request's reload closes that window (``cli/tui.py``
builds its session the same way).

Requests coalesce. Three saves in a row would otherwise start three embeddings
of the same files racing for one store; here a request during a run sets a flag
and exactly one more run follows, with the app's session as it is by then. A
request is also dropped when the files read are the files last read, which is
what lets those two screens post one on every return from the editor without
a reload each time: the screen decides nothing, the files decide.

Stories that cannot be loaded do not hold the facts back. "Both or neither" was the rule once,
and it told a user who had just saved a job, offline or beside one broken story, that there was
none. So a failure still brings the new profile, over the stories already in use if there are any,
and gives the reason in ``waiting``. The one exception is a profile in which a story in use has
lost its job, renamed or deleted: every CV citing that story would fail, so then both stay old.
The files are tried again at every look while a session waits: what has to change may be the
network, not they.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

from textual.message import Message

from lazyapply_core.config import Settings
from lazyapply_core.domain import Profile
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.ingest.errors import ParseError
from lazyapply_core.ingest.loader import load_evidence_if_any
from lazyapply_core.ingest.parser import parse_evidence
from lazyapply_core.ingest.pipeline import ingest, open_store
from lazyapply_core.ingest.profile import every_job_known, load_profile
from lazyapply_core.store import StoreError, uses_server
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.session import Session, reason_to_wait

FAILED = "saved; not in use yet: "
"""The start of what the owner sees when the files saved cannot be loaded as a whole."""

STORIES_LATE = "facts in use; stories not updated yet: "
"""The same when the facts went through and the stories in use are still the old ones."""


class FilesChecked(Message):
    """Facts or Evidence looked at the files (back from an editor, or its tab opened); the
    runner reloads only if what it reads differs from what it last read."""


class Reloaded(Message):
    """The files were read and the store is ready; the app hands ``session`` over."""

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.session = session


class ReloadFailed(Message):
    """Some file on disk cannot be loaded; the old session stays."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.text = text


def reloaded(session: Session) -> Session:
    """``session`` over what the profile and evidence files hold now.

    Not for the UI thread: it may embed. The profile id cannot change, so the
    output folder stays. Stories that cannot be loaded say why in ``waiting``, and those
    in use stay in use; the profile is new all the same.

    Raises:
        ParseError and the other ``USER_ERRORS``: the profile cannot be loaded, or the
            stories cannot and the profile brings nothing new or does not fit those in use.
    """
    profile = load_profile(session.settings.profile_path)
    try:
        return _with_stories(replace(session, profile=profile))
    except (ParseError, EmbeddingError, StoreError) as exc:
        if session.evidence and not _worth_taking(session, profile):
            raise
        saved = count_saved(session.settings.evidence_dir)
        waiting = reason_to_wait(exc, session.needs)

        return replace(session, profile=profile, saved_stories=saved, waiting=waiting)


def _worth_taking(session: Session, profile: Profile) -> bool:
    """Whether ``profile`` is news, and every story in use still has its job in it."""
    changed = profile != session.profile

    return changed and every_job_known(profile, session.evidence.values())


def _with_stories(session: Session) -> Session:
    """``session`` with the stories read and searchable, or the error that prevents it."""
    settings = session.settings
    evidence = load_evidence_if_any(settings.evidence_dir)
    deps = session.deps
    if evidence and uses_server(settings, fake=deps.fake):
        ingest(settings, embedder=deps.embedder, store=deps.store)
    elif evidence:
        store = open_store(settings, embedder=deps.embedder, fake=deps.fake)
        deps = replace(deps, store=store)

    return replace(session, evidence=evidence, deps=deps, saved_stories=len(evidence), waiting="")


def count_saved(evidence_dir: Path) -> int:
    """How many stories the files hold. One that cannot be read counts as one: something is
    written there, and "no story yet" would be false."""
    count = 0
    for path in evidence_dir.glob("*.md"):
        try:
            count += len(parse_evidence(path.read_text(), source_file=path.name))
        except (ParseError, OSError, ValueError):
            count += 1

    return count


def files_seen(settings: Settings) -> str:
    """One digest of the files a reload reads. Contents, not times: two writes
    inside one clock tick would otherwise look like none."""
    paths = [settings.profile_path, *sorted(settings.evidence_dir.glob("*.md"))]
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode())
        try:
            digest.update(path.read_bytes())
        except OSError:
            digest.update(b"?")

    return digest.hexdigest()


class ReloadRunner:
    """Owned by the app. ``request`` and ``finished`` run on the UI thread only."""

    def __init__(self, background: Background, session: Session) -> None:
        self._background = background
        self._seen = "" if session.waiting else files_seen(session.settings)
        self._running = False
        self._pending = False

    def request(self, session: Session) -> None:
        """Reload if the files differ from the last ones read; one more run after the
        current one if it is already going."""
        seen = files_seen(session.settings)
        if seen == self._seen:
            return
        self._seen = seen
        if self._running:
            self._pending = True
            return
        self._start(session)

    def finished(self, session: Session) -> None:
        """A run ended (``session`` is the app's now): run once more if asked meanwhile. If
        it still waits, forget what was read, so the next request tries again."""
        self._running = False
        if self._pending:
            self._pending = False
            self._start(session)
        elif session.waiting:
            self._seen = ""

    def _start(self, session: Session) -> None:
        self._running = True
        self._background.run(lambda: self._work(session))

    def failed(self, session: Session) -> None:
        """A run failed: forget what was read, so the same files are tried again at the next
        request (a provider that was offline may be back), then as ``finished``."""
        self._seen = ""
        self.finished(session)

    def _work(self, session: Session) -> None:
        """Always posts one message: a thread that dies silently would leave the runner
        "running" for good, and no traceback reaches a daemon thread's owner."""
        try:
            fresh = reloaded(session)
        except Exception as exc:  # any failure must reach the owner and free the runner
            self._background.post(ReloadFailed(f"{FAILED}{exc}"))
            return
        self._background.post(Reloaded(fresh))
