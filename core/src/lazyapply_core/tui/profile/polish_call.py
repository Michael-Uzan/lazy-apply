"""One polish call as the thread runs it, and the message that brings its end back.

Split from ``polish_screen``: nothing here may touch a widget, and there everything does. A
failure is part of the message and never raised, since nobody is on the thread to catch it.
"""

from __future__ import annotations

from textual.message import Message

from lazyapply_core.polish.request import Draft, PolishRequest
from lazyapply_core.service import USER_ERRORS, Deps
from lazyapply_core.service.polish import polish_story


class Polished(Message):
    """A polish call ended, with a draft or with why there is none."""

    def __init__(self, token: object, sent: PolishRequest, draft: Draft | None, error: str) -> None:
        super().__init__()
        self.token = token
        self.sent = sent
        self.draft = draft
        self.error = error


def call(token: object, request: PolishRequest, deps: Deps) -> Polished:
    """Make the call and say how it ended, for the screen that holds ``token``."""
    draft: Draft | None = None
    error = ""
    try:
        draft, _ = polish_story(request, deps=deps)
    except USER_ERRORS as exc:
        error = str(exc)
    except Exception as exc:  # a bug must not leave "polishing…" up; say what it was
        error = f"{type(exc).__name__}: {exc}"

    return Polished(token, request, draft, error)
