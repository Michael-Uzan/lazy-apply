"""The SDK's ``messages.parse`` call, answered by ``claude -p``.

Why this exists: the owner runs the pipeline daily, and anyone who clones the
repo already has Claude Code. Paying per token through an API key for either
was the wrong default. ``claude -p`` answers on the user's own subscription.

Why a drop-in client rather than three new extractor, judge and composer
classes: those three already share their retry, telemetry and refusal check
through one ``client.messages.parse`` call, and the composer's ``_call`` was
written to stop that logic being copied. Imitating that one call keeps every
line of it where it is; the backend becomes invisible above this module.

Why each flag:

- The prompt goes on **stdin**. On argv it is readable by every user of the
  machine through ``ps``, and the prompt carries the evidence.
- ``--system-prompt`` *replaces* Claude Code's agent prompt rather than
  appending to it, so the model reads the same instructions on both backends
  and a cached answer means the same thing whichever backend wrote it.
- ``--tools ""``: one structured answer, no agent loop.
- ``--setting-sources ""``: the user's hooks, memory and output styles stay
  out. Measured on the owner's machine, they added ~1,300 input tokens of
  instructions to a bare call -- instructions that would reach CV prose.
- ``--no-session-persistence``: no transcript of the evidence is left in
  ``~/.claude``.
- Not ``--bare``, which would skip all of the above in one flag but refuses
  the OAuth login, and that login *is* the subscription.

Each call runs in a fresh temporary directory, so no project ``CLAUDE.md`` is
discovered on the way.

Thinking is switched off through the environment, because the CLI has no flag
for it. Left on -- the CLI's default -- the first real CV run wrote 34,290
output tokens over 12 calls and took 265 s, and the two backends no longer
answered one cached question the same way. Opus 5.6 and Haiku 5.5 think all the
same, so the newer versions are asked for low effort instead (``models.LOW_EFFORT``).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ValidationError

from lazyapply_core.llm.base import (
    ClaudeCodeError,
    ModelNotFound,
    Runner,
    RunResult,
    UsageLimitError,
)
from lazyapply_core.telemetry.providers import CLAUDE_CODE

RETRY_BACKOFF_S = 2.0
"""Seconds before the first retry, growing linearly. The SDK backs off from
about half a second, but each ``claude`` start already costs a second or two,
so a shorter wait buys nothing."""

CLI_ENV: Mapping[str, str] = {"MAX_THINKING_TOKENS": "0"}
"""Added to the environment of every ``claude`` run: no extended thinking, on the versions that
obey it."""

STRIPPED_ENV = frozenset({"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"})
"""Removed from the environment ``claude`` inherits. Claude Code prefers an
exported key over its own login, so a key in the user's shell would bill every
call per token while the cost report called it subscription use."""

STDERR_TAIL = 300
"""Characters of stderr shown when the CLI fails before its result: enough for
the error line, short enough to stay one line on a terminal."""

USAGE_LIMIT = re.compile(
    r"(?<!not your )usage limit"
    r"|limit reached"
    r"|hit your .{0,40}limit"  # "session", "weekly", "Opus", "monthly spend"
    r"|out of (extra )?usage",
    re.IGNORECASE,
)
"""What an error result says when the subscription limit, not a rate limit, was
hit. Both arrive as a 429, and only the rate limit recovers on a retry. The
wording is from the strings in the 2.1.351 binary, not from a live limit: when
one is seen, add its exact text to the test. "Not your usage limit" is the
CLI's message for a busy server, which does recover."""

TRANSIENT_STATUSES = frozenset({429})
"""API statuses worth another try, besides any 5xx: rate limits recover. A
login or a bad model id will not, and retrying them only delays the message."""

MODEL_NOT_FOUND = (404, "not_found_error")
"""The status and the error type the CLI passes on from the API when the model does not exist.
Both, because a proxy between them can answer 404 for reasons of its own."""

SCHEMA_GIVE_UP = "error_max_structured_output_retries"
"""The CLI's result when the model never produced output matching the schema.
A schema miss, not a failure of the CLI, so it is answered like one."""


INPUT_COUNTS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
"""The three parts the CLI splits a prompt's tokens into. It caches prompts by itself, and then
``input_tokens`` alone is 2. Counted at the full price, though the cached parts are billed a
little above or far below it: close enough for calls that nobody is billed for."""


_running: set[subprocess.Popen[str]] = set()
"""The ``claude`` processes answering right now, so ``stop_running`` can end them."""


def stop_running() -> None:
    """Kill every ``claude`` call in progress; each fails in its own thread.

    For an app that is closing: the child would outlive it and spend the
    subscription on an answer nobody reads.
    """
    for child in tuple(_running):
        child.kill()


def subprocess_runner(
    argv: Sequence[str], *, stdin: str, timeout_s: float, env: Mapping[str, str]
) -> RunResult:
    """The real runner: one ``claude`` process in an empty temporary directory."""
    with (
        tempfile.TemporaryDirectory(prefix="lazyapply-") as workdir,
        subprocess.Popen(
            list(argv),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=workdir,
            env=_child_env(env),
        ) as child,
    ):
        _running.add(child)
        try:
            stdout, stderr = child.communicate(stdin, timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(f"claude took longer than {timeout_s:.0f}s") from exc
        finally:
            if child.poll() is None:  # a timeout, or the thread was interrupted
                child.kill()
            _running.discard(child)

    return RunResult(stdout=stdout, exit_code=child.returncode, stderr=stderr)


def _child_env(added: Mapping[str, str]) -> dict[str, str]:
    """The parent's environment without any Anthropic credential, plus ``added``."""
    inherited = {name: value for name, value in os.environ.items() if name not in STRIPPED_ENV}

    return {**inherited, **added}


@dataclass(frozen=True)
class ClaudeCodeUsage:
    """Token counts as the CLI reports them, under the SDK's attribute names."""

    input_tokens: int
    """All of the prompt, whether or not it went through the prompt cache."""

    output_tokens: int


@dataclass(frozen=True)
class ClaudeCodeResponse:
    """The parts of an SDK ``ParsedMessage`` the three callers read."""

    parsed_output: BaseModel | None
    usage: ClaudeCodeUsage
    provider: str = CLAUDE_CODE


class _Transient(ClaudeCodeError):
    """A failure another try might not repeat."""


@dataclass
class _Messages:
    runner: Runner
    max_retries: int
    timeout_s: float
    binary: str
    sleep: Callable[[float], None]

    def parse(
        self,
        *,
        model: str,
        max_tokens: int,
        system: str,
        messages: list[dict[str, str]],
        output_format: type[BaseModel],
        output_config: Mapping[str, str] | None = None,
    ) -> ClaudeCodeResponse:
        """One structured answer, retried on transient failure.

        ``max_tokens`` is accepted for the SDK's signature and ignored: the CLI
        has no flag for it. Of ``output_config`` only the effort is read.
        """
        if len(messages) != 1 or messages[0].get("role") != "user":
            raise ClaudeCodeError("claude -p takes exactly one user message")

        argv = self._argv(model=model, system=system, output_format=output_format)
        effort = (output_config or {}).get("effort")
        if effort is not None:
            argv += ["--effort", effort]
        stdin = messages[0]["content"]

        for attempt in range(self.max_retries + 1):
            try:
                body = self._run(argv, stdin)
                break
            except _Transient:
                if attempt == self.max_retries:
                    raise
                self.sleep(RETRY_BACKOFF_S * (attempt + 1))

        return _response(body, output_format)

    def _argv(self, *, model: str, system: str, output_format: type[BaseModel]) -> list[str]:
        schema = json.dumps(output_format.model_json_schema())

        return [
            self.binary,
            "-p",
            "--model",
            model,
            "--output-format",
            "json",
            "--json-schema",
            schema,
            "--system-prompt",
            system,
            "--tools",
            "",
            "--setting-sources",
            "",
            "--no-session-persistence",
        ]

    def _run(self, argv: list[str], stdin: str) -> dict[str, Any]:
        """One attempt: the CLI's result object, or a typed failure."""
        try:
            result = self.runner(argv, stdin=stdin, timeout_s=self.timeout_s, env=CLI_ENV)
        except FileNotFoundError as exc:
            raise ClaudeCodeError(
                f"{self.binary!r} not found: install Claude Code and log in, "
                "or set MODEL_BACKEND=api"
            ) from exc
        except TimeoutError as exc:
            raise _Transient(str(exc)) from exc

        try:
            body = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            said = (result.stderr.strip() or result.stdout.strip())[-STDERR_TAIL:]
            raise ClaudeCodeError(
                f"claude exited {result.exit_code} without a result: {said!r}"
            ) from exc

        if not isinstance(body, dict):
            raise ClaudeCodeError(f"claude exited {result.exit_code} without a result")
        if body.get("is_error"):
            message = f"claude: {_reason(body)}"
            if USAGE_LIMIT.search(message):
                raise UsageLimitError(message)
            if body.get("subtype") == SCHEMA_GIVE_UP:
                return body  # no structured output, so the caller sees a schema miss
            status = body.get("api_error_status")
            if (status, body.get("api_error_type")) == MODEL_NOT_FOUND:
                raise ModelNotFound(message)
            transient = isinstance(status, int) and (status in TRANSIENT_STATUSES or status >= 500)
            raise _Transient(message) if transient else ClaudeCodeError(message)

        return body


def _reason(body: dict[str, Any]) -> str:
    """Why the CLI says it failed, from wherever this kind of error puts it."""
    errors = "; ".join(str(error) for error in body.get("errors") or [])
    reason = body.get("result") or errors or body.get("subtype") or "unknown error"

    return str(reason)


def _response(body: dict[str, Any], output_format: type[BaseModel]) -> ClaudeCodeResponse:
    """Validate the structured output; a mismatch is ``None``, as the SDK gives."""
    try:
        parsed: BaseModel | None = output_format.model_validate(body.get("structured_output"))
    except ValidationError:
        parsed = None

    usage = body.get("usage") or {}
    counts = ClaudeCodeUsage(
        input_tokens=sum(int(usage.get(name) or 0) for name in INPUT_COUNTS),
        output_tokens=int(usage.get("output_tokens") or 0),
    )

    return ClaudeCodeResponse(parsed_output=parsed, usage=counts)


@dataclass
class ClaudeCodeClient:
    """Stands in for ``anthropic.Anthropic`` wherever only ``messages.parse`` is used."""

    max_retries: int
    timeout_s: float
    runner: Runner = subprocess_runner
    binary: str = "claude"
    sleep: Callable[[float], None] = time.sleep
    messages: _Messages = field(init=False)

    def __post_init__(self) -> None:
        self.messages = _Messages(
            runner=self.runner,
            max_retries=self.max_retries,
            timeout_s=self.timeout_s,
            binary=self.binary,
            sleep=self.sleep,
        )
