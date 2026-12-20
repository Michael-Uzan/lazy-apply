"""A fake ``claude`` binary, for testing ``ClaudeCodeClient`` with no subprocess.

Outcomes are queued in call order: a ``RunResult`` is returned, an exception
is raised. Stdout is shaped like the real CLI's ``--output-format json``,
trimmed to the fields the client reads.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from lazyapply_core.llm.base import RunResult


@dataclass
class Call:
    argv: list[str]
    stdin: str
    timeout_s: float
    env: dict[str, str]


@dataclass
class FakeRunner:
    outcomes: list[RunResult | BaseException]
    calls: list[Call] = field(default_factory=list)

    def __call__(
        self, argv: Sequence[str], *, stdin: str, timeout_s: float, env: Mapping[str, str]
    ) -> RunResult:
        self.calls.append(Call(argv=list(argv), stdin=stdin, timeout_s=timeout_s, env=dict(env)))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def ok(structured: dict[str, Any], *, input_tokens: int = 10, output_tokens: int = 5) -> RunResult:
    """A successful call whose structured output is ``structured``."""
    body = {
        "type": "result",
        "is_error": False,
        "result": json.dumps(structured),
        "structured_output": structured,
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
    }
    return RunResult(stdout=json.dumps(body), exit_code=0)


def failed(message: str, *, status: int | None = None) -> RunResult:
    """A call the CLI reports as an error, as it does for a bad login or an outage."""
    body = {
        "type": "result",
        "is_error": True,
        "result": message,
        "api_error_status": status,
        "usage": {"input_tokens": 0, "output_tokens": 0},
    }
    return RunResult(stdout=json.dumps(body), exit_code=1)


def errored(subtype: str, *errors: str) -> RunResult:
    """An error result with no ``result`` text: the reason is in ``errors``."""
    body = {
        "type": "result",
        "subtype": subtype,
        "is_error": True,
        "errors": list(errors),
        "usage": {"input_tokens": 10, "output_tokens": 5},
    }
    return RunResult(stdout=json.dumps(body), exit_code=1)
