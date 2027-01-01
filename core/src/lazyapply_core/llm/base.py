"""The process seam under ``ClaudeCodeClient``.

The external service here is a binary, not an HTTP API, so the seam is "run
this argv with this stdin". A fake runner returns recorded CLI output, which
is how the client's request shape and its failure handling are tested with
no ``claude`` installed and no login.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol


class ClaudeCodeError(Exception):
    """``claude -p`` could not answer: not installed, not logged in, an outage,
    or output that is not a result.

    Raised inside ``messages.parse``, where the three callers already wrap any
    exception into their own stage error, so a user sees one line."""


class UsageLimitError(ClaudeCodeError):
    """The subscription's usage limit is reached; nothing will answer until it
    resets.

    A subclass, so every existing ``except ClaudeCodeError`` still catches it,
    and its own type so the queue can pause instead of failing every waiting
    job. The stage errors wrap it, so a caller looks for it along the
    exception's ``__cause__`` chain."""


class ModelNotFound(ClaudeCodeError):
    """``claude -p`` was asked for a model that is not offered: retired, or not in the plan."""


class ModelUnavailable(Exception):
    """Claude does not offer the model a job is set to, on either backend.

    The message is for the user, and names the setting to change. The stage errors wrap it, so
    a caller looks for it along the exception's ``__cause__`` chain, as for ``UsageLimitError``."""


@dataclass(frozen=True)
class RunResult:
    """What one finished run of the binary printed, and how it exited."""

    stdout: str
    exit_code: int
    stderr: str = ""
    """Where the CLI explains a failure that came before its JSON result."""


class Runner(Protocol):
    def __call__(
        self, argv: Sequence[str], *, stdin: str, timeout_s: float, env: Mapping[str, str]
    ) -> RunResult:
        """Run ``argv`` with ``stdin`` and wait for it, with ``env`` added to
        the inherited environment.

        Raises ``FileNotFoundError`` when the binary is missing and
        ``TimeoutError`` when it outlives ``timeout_s``.
        """
