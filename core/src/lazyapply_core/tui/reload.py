"""A save on the profile screen reaches the running app, from the next posting on.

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
what lets the profile screen post one on every return from the editor without
a reload each time: the screen decides nothing, the files decide.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace

from textual.message import Message

from lazyapply_core.config import Settings
from lazyapply_core.ingest.loader import load_evidence_if_any
from lazyapply_core.ingest.pipeline import ingest, open_store
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.store import uses_server
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.session import Session

FAILED = "saved; not in use yet: "
"""The start of what the owner sees when the files saved cannot be loaded as a whole."""


class FilesChecked(Message):
    """The profile screen looked at the files (back from an editor, or a screen popped); the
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
    output folder stays.

    Raises:
        ParseError and the other ``USER_ERRORS``: a file cannot be loaded.
    """
    settings = session.settings
    profile = load_profile(settings.profile_path)
    evidence = load_evidence_if_any(settings.evidence_dir)
    deps = session.deps
    if evidence and uses_server(settings, fake=deps.fake):
        ingest(settings, embedder=deps.embedder, store=deps.store)
    elif evidence:
        store = open_store(settings, embedder=deps.embedder, fake=deps.fake)
        deps = replace(deps, store=store)

    return replace(session, profile=profile, evidence=evidence, deps=deps)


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
        self._seen = files_seen(session.settings)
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
        """A run ended (``session`` is the app's now): run once more if asked meanwhile."""
        self._running = False
        if self._pending:
            self._pending = False
            self._start(session)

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
