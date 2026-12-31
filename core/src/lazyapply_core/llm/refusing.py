"""A client for a start with no Anthropic key: it says so when it is called.

The twin of ``embed/refusing.py``, for the API backend. ``claude -p`` needs none: that client
looks for the program at each call, and already refuses in one sentence when it is missing.
"""

from __future__ import annotations

from typing import Any, NoReturn


class RefusingClient:
    """Answers ``client.messages.parse`` by raising ``ValueError(reason)``, which every stage
    wraps in its own error like any other failed call."""

    def __init__(self, reason: str) -> None:
        self.messages = _Messages(reason)


class _Messages:
    def __init__(self, reason: str) -> None:
        self._reason = reason

    def parse(self, **_: Any) -> NoReturn:
        raise ValueError(self._reason)
