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
