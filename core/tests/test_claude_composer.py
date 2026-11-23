"""The composing model call.

Every test here injects a client, so the suite makes no request and needs no
key. What is being checked is the request shape and the failure handling --
the two things that are easy to get wrong and expensive to find out about
from a real call.

The role, profile and position fixtures are imported from
``test_compose_brief``: a second set of them would drift, and the brief's
fixtures are the ones whose ids these tests assert on. Bare module name
rather than ``tests.``-prefixed because there is no ``tests/__init__.py`` --
pytest puts the directory on ``sys.path`` itself.
"""

from typing import Any

import pytest

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.claude import ClaudeComposer
from lazyapply_core.compose.prompts import POSITION_SYSTEM, SUMMARY_SYSTEM
from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets
from lazyapply_core.telemetry.base import Usage
from test_compose_brief import BY_ID, EMPLOYER, PROFILE, ROLE


class RecordingTelemetry:
    def __init__(self) -> None:
        self.events: list[Usage] = []

    def record(self, event: Usage) -> None:
        self.events.append(event)


class FakeUsage:
    input_tokens = 100
    output_tokens = 50


class FakeResponse:
    def __init__(self, parsed: Any) -> None:
        self.parsed_output = parsed
        self.usage = FakeUsage()
        self.model = "claude-haiku-4-5"


class FakeMessages:
    def __init__(self, *responses: Any, error: Exception | None = None) -> None:
        self._responses = list(responses)
        self._error = error
        self.calls: list[dict[str, Any]] = []

    def parse(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return FakeResponse(self._responses.pop(0))


class FakeClient:
    def __init__(self, *responses: Any, error: Exception | None = None) -> None:
        self.messages = FakeMessages(*responses, error=error)


def bullets_of(*ids: str) -> PositionBullets:
    return PositionBullets(
        bullets=[
            ComposedBullet(
                requirement_id=rid,
                evidence_ids=["ev_test__dashboard"],
                text=f"Did {rid}.",
            )
            for rid in ids
        ]
    )


def composer(client: FakeClient, *, model: str = "claude-haiku-4-5") -> ClaudeComposer:
    return ClaudeComposer(client=client, model=model)


class TestPositionCall:
    def test_the_parsed_bullets_are_returned(self) -> None:
        client = FakeClient(bullets_of("react_production", "event_driven"))

        written = composer(client).write_position(
            EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE
        )

        assert [b.requirement_id for b in written.bullets] == ["react_production", "event_driven"]

    def test_the_request_asks_for_the_schema_as_structured_output(self) -> None:
        """Catches a free-text call with hand-parsing, which is how invented
        citations stop being detectable."""
        client = FakeClient(bullets_of("react_production"))

        composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

        assert client.messages.calls[0]["output_format"] is PositionBullets

    def test_the_prompt_carries_the_brief(self) -> None:
        """Catches a call that sends the system prompt and forgets the data --
        which a model will answer anyway, from nothing."""
        client = FakeClient(bullets_of("react_production"))

        composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

        prompt = client.messages.calls[0]["messages"][0]["content"]
        assert "[ev_test__dashboard]" in prompt
        assert "Northwind Trading" in prompt

    def test_the_position_call_uses_the_position_system_prompt(self) -> None:
        client = FakeClient(bullets_of("react_production"))

        composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

        assert client.messages.calls[0]["system"] == POSITION_SYSTEM

    def test_the_composition_model_is_the_one_asked_for(self) -> None:
        """Catches a hard-coded model id, which would make position_key lie:
        the key folds in settings.composition_model."""
        client = FakeClient(bullets_of("react_production"))

        composer(client, model="claude-sonnet-5").write_position(
            EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE
        )

        assert client.messages.calls[0]["model"] == "claude-sonnet-5"


class TestSummaryCall:
    def test_the_summary_text_is_returned(self) -> None:
        client = FakeClient(ComposedSummary(text="Full-stack engineer."))

        written = composer(client).write_summary((), role=ROLE, profile=PROFILE)

        assert written.text == "Full-stack engineer."

    def test_the_summary_uses_its_own_system_prompt(self) -> None:
        """The two calls have different rules -- the summary must not cite and
        is written from the bullets rather than from evidence. Catches one
        shared prompt."""
        client = FakeClient(ComposedSummary(text="x"))

        composer(client).write_summary((), role=ROLE, profile=PROFILE)

        assert client.messages.calls[0]["system"] == SUMMARY_SYSTEM
        assert client.messages.calls[0]["system"] != POSITION_SYSTEM

    def test_the_summary_prompt_carries_the_bullets_already_written(self) -> None:
        """The summary runs last so it can introduce the lines that actually
        survived. Catches a call that sends only the facts."""
        client = FakeClient(ComposedSummary(text="x"))
        bullets = (
            ComposedBullet(
                requirement_id="react_production",
                evidence_ids=["ev_test__dashboard"],
                text="Rebuilt the dashboard, cutting render time 40%.",
            ),
        )

        composer(client).write_summary(bullets, role=ROLE, profile=PROFILE)

        assert "cutting render time 40%" in client.messages.calls[0]["messages"][0]["content"]


class TestFailures:
    def test_a_provider_error_becomes_a_composition_error(self) -> None:
        """Catches a raw SDK exception reaching the CLI as a traceback."""
        client = FakeClient(error=RuntimeError("rate limited"))

        with pytest.raises(CompositionError, match="rate limited"):
            composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

    def test_no_structured_output_becomes_a_composition_error(self) -> None:
        """A refusal, or a stop before the schema was satisfied. Catches
        passing None onward, which surfaces far away as an unrelated error."""
        client = FakeClient(None)

        with pytest.raises(CompositionError, match="no structured output"):
            composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

    def test_the_wrong_schema_back_is_also_a_composition_error(self) -> None:
        """The summary schema returned from a position call satisfies
        ``is not None``. Catches an emptiness check in place of a type check,
        which would hand compose.content an object with no ``bullets``."""
        client = FakeClient(ComposedSummary(text="not bullets"))

        with pytest.raises(CompositionError, match="no structured output"):
            composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

    def test_a_missing_api_key_is_reported_before_any_call(self) -> None:
        with pytest.raises(CompositionError, match="ANTHROPIC_API_KEY"):
            ClaudeComposer(api_key="")


class TestTelemetry:
    def test_every_call_is_recorded(self) -> None:
        """``lazyapply cost`` has to report CV spend beside fit spend. Catches
        a composer wired without telemetry, which makes the whole cost report
        quietly wrong rather than visibly missing."""
        telemetry = RecordingTelemetry()
        client = FakeClient(bullets_of("react_production"))

        ClaudeComposer(
            client=client,
            model="claude-haiku-4-5",
            telemetry=telemetry,
            command="cv",
            run="r1",
        ).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

        assert len(telemetry.events) == 1
        assert telemetry.events[0].command == "cv"
