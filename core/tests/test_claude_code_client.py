"""``ClaudeCodeClient``: the SDK's ``messages.parse`` call, answered by ``claude -p``."""

from __future__ import annotations

import json
import threading
import time

import pytest

from claude_code_fixtures import FakeRunner, errored, failed, model_missing, ok
from lazyapply_core.domain import RequirementCategory, RequirementKind
from lazyapply_core.llm.base import ClaudeCodeError, ModelNotFound, RunResult, UsageLimitError
from lazyapply_core.llm.claude_code import (
    ClaudeCodeClient,
    ClaudeCodeResponse,
    stop_running,
    subprocess_runner,
)
from lazyapply_core.retrieve.schema import ExtractedRequirement, ExtractedRole

RESULT = ExtractedRole(
    title="Senior Full-Stack Engineer",
    company="Meridian",
    requirements=[
        ExtractedRequirement(
            id="react",
            text="Built production web applications with React",
            kind=RequirementKind.MUST_HAVE,
            category=RequirementCategory.SKILL,
        )
    ],
)
STRUCTURED = RESULT.model_dump(mode="json")


def _client(
    runner: FakeRunner, *, max_retries: int = 0, sleeps: list[float] | None = None
) -> ClaudeCodeClient:
    record = sleeps if sleeps is not None else []
    return ClaudeCodeClient(
        runner=runner, max_retries=max_retries, timeout_s=42.0, sleep=record.append
    )


def _parse(
    client: ClaudeCodeClient, prompt: str = "A posting.", system: str = "SYS"
) -> ClaudeCodeResponse:
    return client.messages.parse(
        model="claude-haiku-4-5",
        max_tokens=100,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_format=ExtractedRole,
    )


def _after(argv: list[str], flag: str) -> str:
    return argv[argv.index(flag) + 1]


class TestArgv:
    def test_prompt_is_on_stdin_not_argv(self) -> None:
        """Catches a client that passes the prompt as a positional argument,
        where every user on the machine can read it through ``ps`` -- and the
        prompt carries the evidence, which is the private part."""
        runner = FakeRunner([ok(STRUCTURED)])
        _parse(_client(runner), prompt="SECRET evidence")

        call = runner.calls[0]
        assert call.stdin == "SECRET evidence"
        assert not any("SECRET" in arg for arg in call.argv)

    def test_isolation_flags_are_always_passed(self) -> None:
        """Catches a call that inherits the user's Claude Code setup. Measured:
        the owner's hooks and memory add ~1,300 tokens of instructions to a bare
        call, which would reach CV prose. Also catches ``--bare``, which refuses
        the OAuth login that *is* the subscription."""
        runner = FakeRunner([ok(STRUCTURED)])
        _parse(_client(runner))

        argv = runner.calls[0].argv
        assert "-p" in argv
        assert _after(argv, "--tools") == ""
        assert _after(argv, "--setting-sources") == ""
        assert "--no-session-persistence" in argv
        assert _after(argv, "--output-format") == "json"
        assert "--bare" not in argv

    def test_system_prompt_replaces_claude_codes_own(self) -> None:
        """Catches ``--append-system-prompt``: the model would read Claude
        Code's agent instructions ahead of ours, so the two backends would
        answer the same cached question differently."""
        runner = FakeRunner([ok(STRUCTURED)])
        _parse(_client(runner), system="You extract requirements.")

        argv = runner.calls[0].argv
        assert _after(argv, "--system-prompt") == "You extract requirements."
        assert "--append-system-prompt" not in argv

    def test_schema_and_model_are_passed(self) -> None:
        """Catches a call that drops the schema, so the answer arrives as
        prose, or one that runs whatever model the user's CLI defaults to while
        the cache key names another."""
        runner = FakeRunner([ok(STRUCTURED)])
        _parse(_client(runner))

        argv = runner.calls[0].argv
        assert json.loads(_after(argv, "--json-schema")) == ExtractedRole.model_json_schema()
        assert _after(argv, "--model") == "claude-haiku-4-5"

    def test_timeout_is_passed_to_the_runner(self) -> None:
        """Catches a call with no timeout, which hangs a whole CV run on one
        stuck subprocess."""
        runner = FakeRunner([ok(STRUCTURED)])
        _parse(_client(runner))

        assert runner.calls[0].timeout_s == 42.0

    def test_thinking_is_switched_off(self) -> None:
        """Catches the CLI's default left in place: ``claude -p`` thinks before
        every answer, and the SDK path never does. Measured on the first real
        CV run: 34,290 output tokens over 12 calls and 265 s. It also breaks the
        promise that both backends answer one cached question the same way."""
        runner = FakeRunner([ok(STRUCTURED)])
        _parse(_client(runner))

        assert runner.calls[0].env["MAX_THINKING_TOKENS"] == "0"


class TestResponse:
    def test_structured_output_becomes_a_validated_model(self) -> None:
        """Catches a client that hands back the raw dict: the callers'
        ``isinstance`` guard would read it as a refusal and fail every call."""
        response = _parse(_client(FakeRunner([ok(STRUCTURED)])))

        assert response.parsed_output == RESULT

    def test_usage_is_read_from_the_cli(self) -> None:
        """Catches usage left at zero, which would make the cost report claim
        a CV run used none of the subscription."""
        runner = FakeRunner([ok(STRUCTURED, input_tokens=10, output_tokens=5)])
        response = _parse(_client(runner))

        assert response.usage.input_tokens == 10
        assert response.usage.output_tokens == 5
        assert response.provider == "claude-code"

    def test_tokens_in_the_prompt_cache_are_counted(self) -> None:
        """Catches ``input_tokens`` read alone: for a cached prompt the CLI puts nearly all of
        it under two other names, so the cost report counted 2 tokens of 650."""
        structured = ok(
            STRUCTURED,
            input_tokens=2,
            cache_creation_input_tokens=632,
            cache_read_input_tokens=100,
        )

        assert _parse(_client(FakeRunner([structured]))).usage.input_tokens == 734

    def test_output_that_misses_the_schema_is_none_not_an_error(self) -> None:
        """Catches a client that raises on a schema mismatch. The composer's
        one retry with feedback runs only when ``parsed_output`` is not the
        schema, so raising here would skip the repair the SDK path gets."""
        response = _parse(_client(FakeRunner([ok({"title": "x"})])))

        assert response.parsed_output is None

    def test_the_cli_giving_up_on_the_schema_is_none_too(self) -> None:
        """Catches the CLI's own give-up raised as fatal. It is the same schema
        miss as above under another name, and raising it skipped the composer's
        retry: a whole CV died on one omitted field."""
        runner = FakeRunner([errored("error_max_structured_output_retries")])

        response = _parse(_client(runner, max_retries=3))

        assert response.parsed_output is None
        assert response.usage.output_tokens == 5
        assert len(runner.calls) == 1


class TestFailure:
    def test_missing_binary_says_to_install_claude_code(self) -> None:
        """Catches a bare ``FileNotFoundError`` traceback for a first-time user
        who has not installed Claude Code."""
        runner = FakeRunner([FileNotFoundError("claude")])

        with pytest.raises(ClaudeCodeError, match="install") as caught:
            _parse(_client(runner))
        assert "claude" in str(caught.value).lower()

    def test_error_result_is_raised_with_the_clis_message(self) -> None:
        """Catches a login failure retried as if it were an outage, and one
        reported without the CLI's own words -- which are the only ones that
        say what to do."""
        runner = FakeRunner([failed("Invalid API key · Please run /login")])

        with pytest.raises(ClaudeCodeError, match="Please run /login"):
            _parse(_client(runner, max_retries=3))
        assert len(runner.calls) == 1

    def test_a_reason_in_errors_is_shown(self) -> None:
        """Catches a client that reads only ``result``: some error results
        have none, and the run failed with "claude: unknown error" while the
        cause sat in ``errors``."""
        runner = FakeRunner([errored("error_during_execution", "model is not available")])

        with pytest.raises(ClaudeCodeError, match="model is not available"):
            _parse(_client(runner))

    def test_an_error_with_no_text_names_its_subtype(self) -> None:
        """Catches "unknown error" when the subtype is all the CLI said."""
        runner = FakeRunner([errored("error_max_turns")])

        with pytest.raises(ClaudeCodeError, match="error_max_turns"):
            _parse(_client(runner))

    def test_the_usage_limit_is_recognised_in_errors(self) -> None:
        """Catches a limit check that reads only ``result``, so the queue would
        fail every waiting job instead of pausing."""
        runner = FakeRunner([errored("error_during_execution", "You've hit your weekly limit")])

        with pytest.raises(UsageLimitError):
            _parse(_client(runner))

    def test_stdout_that_is_not_json_names_the_exit_code(self) -> None:
        """Catches a ``JSONDecodeError`` traceback when the CLI crashes and
        prints something other than its result."""
        runner = FakeRunner([RunResult(stdout="Segmentation fault", exit_code=139)])

        with pytest.raises(ClaudeCodeError, match="139"):
            _parse(_client(runner))

    def test_a_crash_before_the_result_shows_stderr(self) -> None:
        """Catches stderr thrown away: when the CLI dies before writing its
        result -- an old version rejecting a flag, a Node crash -- stdout is
        empty and stderr is the only place the cause is written."""
        crash = RunResult(stdout="", exit_code=1, stderr="error: unknown option '--tools'")

        with pytest.raises(ClaudeCodeError, match="unknown option '--tools'"):
            _parse(_client(FakeRunner([crash])))

    def test_transient_failures_are_retried_up_to_max_retries(self) -> None:
        """Catches a client that gives up on the first overload or timeout,
        where the SDK path would have retried with backoff."""
        sleeps: list[float] = []
        runner = FakeRunner([failed("Overloaded", status=529), TimeoutError(), ok(STRUCTURED)])

        response = _parse(_client(runner, max_retries=2, sleeps=sleeps))

        assert response.parsed_output == RESULT
        assert len(runner.calls) == 3
        assert len(sleeps) == 2

    def test_retries_stop_at_max_retries(self) -> None:
        """Catches an unbounded retry loop against a provider that is down."""
        runner = FakeRunner([failed("boom", status=500), failed("boom", status=500)])

        with pytest.raises(ClaudeCodeError, match="boom"):
            _parse(_client(runner, max_retries=1))
        assert len(runner.calls) == 2

    def test_the_usage_limit_is_its_own_error(self) -> None:
        """Catches the subscription limit retried as transient: it arrives as a
        429, so five queued jobs would each hang through every backoff, and the
        queue could never tell it apart from a failure and pause."""
        runner = FakeRunner([failed("Claude AI usage limit reached|1765900800", status=429)])

        with pytest.raises(UsageLimitError):
            _parse(_client(runner, max_retries=3))
        assert len(runner.calls) == 1

    @pytest.mark.parametrize(
        "message",
        [
            "You've hit your session limit · resets 3:45pm",
            "You've hit your weekly limit · resets Mon 9am",
            "You've hit your Opus limit",
            "You've hit your monthly spend limit · /usage-credits to raise it",
            "You're out of usage credits. Run /usage-credits to keep using Claude Code",
            "You're out of extra usage",
        ],
    )
    def test_every_wording_of_the_limit_is_recognised(self, message: str) -> None:
        """Catches markers that know one phrase: the CLI names the limit that
        was hit, so "session limit" was retried three times and then failed
        every waiting job. Wording from the 2.1.351 binary."""
        runner = FakeRunner([failed(message, status=429)])

        with pytest.raises(UsageLimitError):
            _parse(_client(runner, max_retries=3))

    def test_a_server_side_limit_says_it_is_not_the_usage_limit(self) -> None:
        """Catches a bare "usage limit" match: the CLI's message for a busy
        server contains those words, and would pause the queue for hours."""
        busy = "Server is temporarily limiting requests (not your usage limit)"
        runner = FakeRunner([failed(busy, status=429), ok(STRUCTURED)])

        assert _parse(_client(runner, max_retries=1)).parsed_output == RESULT

    def test_a_plain_rate_limit_is_still_retried(self) -> None:
        """Catches the usage-limit check swallowing ordinary 429s, which do
        recover after a backoff."""
        runner = FakeRunner([failed("rate limited", status=429), ok(STRUCTURED)])

        assert _parse(_client(runner, max_retries=1)).parsed_output == RESULT

    def test_a_missing_model_is_its_own_error_and_is_asked_for_once(self) -> None:
        """Catches a retired model reported like any failure, so that the queue fails one
        posting after another, or retried, though no wait brings it back."""
        runner = FakeRunner([model_missing()])

        with pytest.raises(ModelNotFound):
            _parse(_client(runner, max_retries=3))
        assert len(runner.calls) == 1

    def test_another_404_is_not_a_missing_model(self) -> None:
        """Catches the status read alone: a proxy's 404 would tell the user to pick another
        model, which changes nothing."""
        runner = FakeRunner([failed("page not found", status=404)])

        with pytest.raises(ClaudeCodeError) as caught:
            _parse(_client(runner))
        assert not isinstance(caught.value, ModelNotFound)


class TestSubprocessRunner:
    """The real runner, run against ``/usr/bin/env`` -- a local process, no
    ``claude`` and no network -- to see the environment the child gets."""

    def test_an_exported_api_key_never_reaches_claude(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Catches the parent environment passed through whole. Claude Code
        prefers an exported ``ANTHROPIC_API_KEY`` over its own login, so a user
        with the key in their shell would be billed per token while the cost
        report said the run was on their subscription and not billed."""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-leak")
        monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok-should-not-leak")

        result = subprocess_runner(["/usr/bin/env"], stdin="", timeout_s=10.0, env={})

        assert "should-not-leak" not in result.stdout

    def test_the_added_environment_reaches_the_child(self) -> None:
        """Catches ``env`` accepted and dropped, which would leave thinking on."""
        result = subprocess_runner(
            ["/usr/bin/env"], stdin="", timeout_s=10.0, env={"MAX_THINKING_TOKENS": "0"}
        )

        assert "MAX_THINKING_TOKENS=0" in result.stdout

    def test_stop_running_ends_a_call_in_progress(self) -> None:
        """Catches a quit that leaves ``claude`` answering a question nobody
        will read, on the owner's subscription."""
        done: list[RunResult] = []
        call = threading.Thread(
            target=lambda: done.append(
                subprocess_runner(["/bin/sleep", "20"], stdin="", timeout_s=30.0, env={})
            )
        )
        call.start()
        deadline = time.monotonic() + 10
        while call.is_alive() and time.monotonic() < deadline:
            stop_running()
            call.join(0.05)

        assert not call.is_alive()
        assert done[0].exit_code != 0
