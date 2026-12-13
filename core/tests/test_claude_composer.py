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
from lazyapply_core.compose.prompts import (
    PICK_SYSTEM,
    POSITION_SYSTEM,
    RETRY_FEEDBACK,
    SUMMARY_SYSTEM,
)
from lazyapply_core.compose.schema import (
    ComposedBullet,
    ComposedSummary,
    PickedTitle,
    PositionBullets,
)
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


class TestPickCall:
    def test_the_pick_asks_for_a_number_from_the_titles(self) -> None:
        """Catches a free-text answer, which could name a title the candidate
        never listed."""
        client = FakeClient(PickedTitle(entry=1))

        picked = composer(client).pick_title(ROLE, ("Full-Stack Engineer",))

        call = client.messages.calls[0]
        assert picked.entry == 1
        assert call["system"] == PICK_SYSTEM
        assert call["output_format"] is PickedTitle
        assert "1. Full-Stack Engineer" in call["messages"][0]["content"]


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
        passing None onward, which surfaces far away as an unrelated error.

        Two responses queued, not one, because a schema failure is retried
        once -- see ``TestTheSchemaRetry``. Both refuse, so the error still
        escapes."""
        client = FakeClient(None, None)

        with pytest.raises(CompositionError, match="no structured output"):
            composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

    def test_the_wrong_schema_back_is_also_a_composition_error(self) -> None:
        """The summary schema returned from a position call satisfies
        ``is not None``. Catches an emptiness check in place of a type check,
        which would hand compose.content an object with no ``bullets``.

        Queued twice for the same reason as above: the retry consumes a second
        response, and a model confused about which schema it was asked for is
        no more likely to get it right the second time."""
        client = FakeClient(
            ComposedSummary(text="not bullets"), ComposedSummary(text="still not bullets")
        )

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


class TestTheSchemaRetry:
    """One retry when the envelope comes back wrong, then an honest failure.

    Bounded at one for the same reason ``REPAIR_LIMIT`` is: a model that could
    not satisfy the schema when told what was wrong with its last attempt will
    not satisfy it on a third ask. The retry earns its place only because the
    sunk cost is already paid -- a CV dying on its fourth position has already
    paid for the first three.
    """

    def test_a_refusal_is_retried_once_and_the_second_answer_is_used(self) -> None:
        """Catches a composer that gives up on the first bad response, which
        discards every position already paid for in this CV."""
        client = FakeClient(None, bullets_of("react_production"))

        written = composer(client).write_position(
            EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE
        )

        assert len(client.messages.calls) == 2
        assert [b.requirement_id for b in written.bullets] == ["react_production"]

    def test_the_retry_carries_the_failure_back_to_the_model(self) -> None:
        """A retry that re-sends the identical prompt is a coin flip. Catches
        one that drops the feedback, and checks the system prompt is reused
        byte for byte -- the envelope failed, not the instructions."""
        client = FakeClient(None, bullets_of("react_production"))

        composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

        first, second = client.messages.calls
        first_prompt = first["messages"][0]["content"]
        second_prompt = second["messages"][0]["content"]

        assert second_prompt.startswith(first_prompt)
        assert second_prompt != first_prompt
        assert RETRY_FEEDBACK in second_prompt
        assert second["system"] == first["system"] == POSITION_SYSTEM

    def test_the_second_failure_raises_and_stops(self) -> None:
        """The bound. Catches a retry loop with no limit, which would spend a
        call per attempt against a model that is going to keep refusing."""
        client = FakeClient(None, None)

        with pytest.raises(CompositionError, match="no structured output"):
            composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

        assert len(client.messages.calls) == 2

    def test_a_provider_error_is_not_retried_here(self) -> None:
        """The SDK already retries transport faults ``max_retries`` times with
        backoff. Catches a retry that wraps provider errors too, which would
        multiply the two bounds into 2 x max_retries requests for one call."""
        client = FakeClient(error=RuntimeError("rate limited"))

        with pytest.raises(CompositionError, match="rate limited"):
            composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

        assert len(client.messages.calls) == 1

    def test_the_summary_call_retries_too(self) -> None:
        """The retry belongs to the shared ``_call``, not to one method.
        Catches it bolted onto write_position only, leaving the summary -- the
        one element the trim loop cannot shrink -- with no second chance."""
        client = FakeClient(None, ComposedSummary(text="Did things."))

        written = composer(client).write_summary((), role=ROLE, profile=PROFILE)

        assert len(client.messages.calls) == 2
        assert written.text == "Did things."
        assert client.messages.calls[1]["system"] == SUMMARY_SYSTEM


class TestRankingCall:
    def test_the_request_asks_for_ranked_projects_as_structured_output(self) -> None:
        """Catches a free-text ranking parsed by hand, where an id the model
        was never offered could slip through unremarked."""
        from lazyapply_core.compose.base import ProjectDigest
        from lazyapply_core.compose.schema import ProjectPick, RankedProjects

        ranked = RankedProjects(order=[ProjectPick(position_id="hlid", reason="agents")])
        client = FakeClient(ranked)
        digest = ProjectDigest(position_id="hlid", name="Hlid", blocks=("Agent loop [llm]",))

        result = composer(client).rank_projects(ROLE, (digest,))

        assert result == ranked
        assert client.messages.calls[0]["output_format"] is RankedProjects
