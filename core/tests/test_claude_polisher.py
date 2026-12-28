"""The two polishers, and the service call over them, with no key and no network."""

from __future__ import annotations

import json
import re
import traceback
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from evidence_fixtures import ANSWERS, TITLE
from lazyapply_core.config import MAX_POLISH_QUESTIONS, REPO_ROOT, Settings, load_settings
from lazyapply_core.polish import build_polisher
from lazyapply_core.polish.base import PolishError
from lazyapply_core.polish.check import Failure
from lazyapply_core.polish.claude import ClaudePolisher
from lazyapply_core.polish.fake import FakePolisher
from lazyapply_core.polish.prompts import POLISH_SYSTEM
from lazyapply_core.polish.request import PolishRequest, brief
from lazyapply_core.polish.schema import PolishedStory
from lazyapply_core.service import USER_ERRORS, build_deps, polish_story
from lazyapply_core.stories.templates import template_by_slug
from lazyapply_core.telemetry import JsonlTelemetry, Run

RESULT = PolishedStory(paragraph="Built it with Kubernetes.", tags=[], questions=[])


@dataclass
class StubMessages:
    calls: list[dict[str, Any]] = field(default_factory=list)
    error: Exception | None = None
    parsed: PolishedStory | None = field(default_factory=lambda: RESULT)

    def parse(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        usage = type("Usage", (), {"input_tokens": 700, "output_tokens": 90})()

        return type("Response", (), {"parsed_output": self.parsed, "usage": usage})()


@dataclass
class StubClient:
    messages: StubMessages = field(default_factory=StubMessages)


def _polisher(stub: StubClient, **options: Any) -> ClaudePolisher:
    return ClaudePolisher(client=stub, model="claude-opus-5", **options)


def _request(slug: str = "high-impact-work", answers: dict[str, str] = ANSWERS) -> PolishRequest:
    template = template_by_slug(slug)
    assert template is not None

    return PolishRequest(
        template=template, title=TITLE, answers=dict(answers), job_title="Engineer"
    )


class TestRequest:
    def test_sends_the_brief_with_the_model_prompt_and_schema(self) -> None:
        """Catches a call that names another model, drops the system prompt, or
        asks for free text that would have to be parsed."""
        stub = StubClient()

        answer = _polisher(stub).polish("the brief")

        (call,) = stub.messages.calls
        assert call["model"] == "claude-opus-5"
        assert call["system"] == POLISH_SYSTEM
        assert call["output_format"] is PolishedStory
        assert call["messages"] == [{"role": "user", "content": "the brief"}]
        assert answer is RESULT

    def test_the_prompt_holds_no_number_but_the_cap(self) -> None:
        """Catches a number typed into the prompt, which the code's cap or a
        test could then disagree with. An example figure would also be copied."""
        assert re.findall(r"\d+", POLISH_SYSTEM) == [str(MAX_POLISH_QUESTIONS)]

    def test_the_settings_model_is_the_one_used(self) -> None:
        """Catches the polisher built on the cheap composition or judgment model."""
        settings = Settings(polish_model="claude-sonnet-5", model_backend="claude-code")

        polisher = build_polisher(settings)

        assert isinstance(polisher, ClaudePolisher)
        assert polisher.model_id == "claude-sonnet-5"
        assert Settings.model_fields["polish_model"].default == "claude-opus-5"


class TestFailures:
    def test_a_provider_error_becomes_a_polish_error(self) -> None:
        """Catches a usage limit reaching the screen as a traceback."""
        stub = StubClient()
        stub.messages.error = RuntimeError("usage limit reached")

        with pytest.raises(PolishError, match="usage limit") as raised:
            _polisher(stub).polish("the brief")

        assert raised.value.__cause__ is stub.messages.error
        assert PolishError in USER_ERRORS

    def test_no_structured_output_is_a_polish_error(self) -> None:
        """Catches None passed on as a story after a refusal or a schema miss."""
        stub = StubClient()
        stub.messages.parsed = None

        with pytest.raises(PolishError, match="no structured output"):
            _polisher(stub).polish("the brief")

    def test_a_draft_that_fails_validation_is_not_quoted(self) -> None:
        """Catches pydantic's message, which quotes the draft, shown on screen or in
        a traceback: the story is the private part."""
        with pytest.raises(ValidationError) as invalid:
            PolishedStory.model_validate({"paragraph": "my secret story", "tags": "secret"})
        stub = StubClient()
        stub.messages.error = invalid.value

        with pytest.raises(PolishError) as raised:
            _polisher(stub).polish("the brief")

        assert str(raised.value) == "claude-opus-5 returned no structured output"
        assert "secret" not in "".join(traceback.format_exception(raised.value))

    def test_a_provider_message_is_cut_to_one_line(self) -> None:
        """Catches a multi-line provider message breaking the screen's one status line."""
        stub = StubClient()
        stub.messages.error = RuntimeError("usage limit reached\nresets at noon\n")

        with pytest.raises(PolishError) as raised:
            _polisher(stub).polish("the brief")

        assert str(raised.value) == "claude-opus-5: usage limit reached"


def test_the_prompt_explains_list_fields_and_refused_facts() -> None:
    """Catches a question about tools asked as prose, and a refused word dropped along
    with the fact the owner did give."""
    assert 'use="tags"' in POLISH_SYSTEM
    assert "comma-separated" in POLISH_SYSTEM
    assert "own word or figure" in POLISH_SYSTEM
    assert "exactly as it appears in the notes" in POLISH_SYSTEM


def test_telemetry_holds_counts_and_no_story_text(tmp_path: Path) -> None:
    """Catches the brief or the draft written into the usage log, which is the
    private part of a call."""
    log = tmp_path / "usage.jsonl"
    polisher = _polisher(StubClient(), telemetry=JsonlTelemetry(log), command="tui", run="abc")

    polisher.polish(brief(_request()))

    text = log.read_text(encoding="utf-8")
    record = json.loads(text)
    assert (record["command"], record["run"], record["input_tokens"]) == ("tui", "abc", 700)
    for private in (TITLE, ANSWERS["problem"], "Kubernetes"):
        assert private not in text


class TestFake:
    @pytest.mark.parametrize("slug", ["high-impact-work", "side-project"])
    def test_its_draft_passes_the_check(self, slug: str, deps_fake: Any) -> None:
        """Catches a fake whose draft the check refuses, which would leave every
        offline run unable to accept anything."""
        answers = {
            "problem": "Every team had its own buttons.",
            "what you did": "I Led a rebuild\nin React, two years, 30% faster",
            "what you built": "the sync engine for 200 users",
            "tools": "react, storybook",
        }

        draft, failures = polish_story(_request(slug, answers), deps=deps_fake)

        assert failures == ()
        assert draft.paragraph
        assert [question.field for question in draft.questions] == ["result"]

    def test_it_joins_the_prose_answers_and_keeps_the_brief(self) -> None:
        """Catches a fake that returns canned prose, so that a screen test could
        not tell whether an answer reached the call."""
        fake = FakePolisher()
        sent = brief(_request())

        answer = fake.polish(sent)

        assert fake.briefs == [sent]
        assert answer.paragraph.startswith("every team built its own buttons. listed every")
        assert "storybook" not in answer.paragraph

    def test_build_polisher_fake_needs_no_backend(self) -> None:
        """Catches ``--fake`` building a real client."""
        assert isinstance(build_polisher(Settings(), fake=True), FakePolisher)


class TestService:
    def test_returns_the_draft_with_what_the_check_refuses(self, deps_fake: Any) -> None:
        """Catches a service that drafts and never checks, or checks the model's
        raw answer and not the draft shown."""
        deps = replace(deps_fake, polisher=_polisher(StubClient()))

        draft, failures = polish_story(_request(), deps=deps)

        assert draft.paragraph == RESULT.paragraph
        assert failures == (Failure(kind="tool", text="kubernetes"),)

    def test_an_empty_paragraph_is_not_an_error(self, deps_fake: Any) -> None:
        """Catches a story with little written raising instead of showing the
        questions that would fill it."""
        draft, failures = polish_story(_request(answers={}), deps=deps_fake)

        assert (draft.paragraph, failures) == ("", ())
        assert draft.questions


@pytest.fixture
def deps_fake(tmp_path: Path) -> Any:
    settings = load_settings(REPO_ROOT / "data/example", tmp_path)

    return build_deps(settings, fake=True, run=Run.off(), search=False)
