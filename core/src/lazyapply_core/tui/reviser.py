"""One revision at a time per CV, whichever screen asked for it.

A move is a model call of up to a minute, and the owner may leave the review
screen while it runs. "Busy" was once a flag on that screen: reopening the CV
gave a fresh screen that allowed a second move, which started from the same
version as the first and silently undid it. So the app owns this, keyed by
the CV, and the result is a message to the app, which updates any screen
showing that CV and says so wherever the owner is.

``start`` and ``finished`` run on the UI thread, so the set needs no lock.
"""

from __future__ import annotations

from textual.message import Message

from lazyapply_core.domain import Revision
from lazyapply_core.service import USER_ERRORS, revise_cv
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.session import Session


class Revised(Message):
    """A move ended, done or refused."""

    def __init__(self, plan_key: str, text: str, severity: str) -> None:
        super().__init__()
        self.plan_key = plan_key
        self.text = text
        self.severity = severity


class Reviser:
    def __init__(self, background: Background, session: Session) -> None:
        self._background = background
        self._session = session
        self._running: set[str] = set()

    def use(self, session: Session) -> None:
        """Settings changed: the next move uses ``session``. UI thread only."""
        self._session = session

    @property
    def running(self) -> bool:
        return bool(self._running)

    def busy(self, plan_key: str) -> bool:
        return plan_key in self._running

    def start(self, plan_key: str, revision: Revision) -> bool:
        """Begin the move. False if this CV already has one running."""
        if self.busy(plan_key):
            return False
        self._running.add(plan_key)
        self._background.run(lambda: self._revise(plan_key, revision))

        return True

    def finished(self, plan_key: str) -> None:
        self._running.discard(plan_key)

    def _revise(self, plan_key: str, revision: Revision) -> None:
        label = revision.move.value.replace("_", " ")
        session = self._session  # once: the UI thread may replace it meanwhile
        try:
            revise_cv(
                plan_key,
                revision,
                profile=session.profile,
                evidence=session.evidence,
                deps=session.deps,
            )
            text, severity = f"{label}: done", "information"
        except USER_ERRORS as exc:
            text, severity = str(exc), "warning"
        except Exception as exc:  # a bug must not kill the app; say what it was
            text, severity = f"{type(exc).__name__}: {exc}", "error"
        self._background.post(Revised(plan_key, text, severity))
