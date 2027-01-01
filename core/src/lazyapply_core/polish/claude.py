"""Story polishing via the Claude API, or ``claude -p`` standing in for it.

The only module that talks to a model about a story. It sends the brief and hands back the
schema as it came: what is kept of it is ``request.to_draft``'s decision, and whether the
paragraph can be trusted is ``check``'s. Nothing is cached, because a second press of the
polish key is a request for another draft.
"""

from __future__ import annotations

from time import perf_counter
from typing import Any

from pydantic import ValidationError

from lazyapply_core.llm import ask
from lazyapply_core.llm.base import ModelUnavailable
from lazyapply_core.models import ModelJob
from lazyapply_core.polish.base import PolishError
from lazyapply_core.polish.prompts import POLISH_SYSTEM
from lazyapply_core.polish.schema import PolishedStory
from lazyapply_core.telemetry.base import NullTelemetry, Telemetry
from lazyapply_core.telemetry.providers import record_anthropic

MAX_OUTPUT_TOKENS = 4000
"""One paragraph, a few tags and a few questions come to far less. The room is for a story
with pages of notes, where a cut-off answer would be no answer at all."""


class ClaudePolisher:
    def __init__(
        self,
        *,
        model: str,
        client: Any,
        telemetry: Telemetry | None = None,
        command: str = "polish",
        run: str = "",
    ) -> None:
        """
        Args:
            client: Anything with the SDK's ``messages.parse``, from
                ``llm.build_client``. Tests inject a stub.
        """
        self._model = model
        self._client = client
        self._telemetry = telemetry or NullTelemetry()
        self._command = command
        self._run = run

    @property
    def model_id(self) -> str:
        return self._model

    def polish(self, brief: str) -> PolishedStory:
        started = perf_counter()
        try:
            response = ask(
                self._client,
                job=ModelJob.POLISH,
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=POLISH_SYSTEM,
                prompt=brief,
                output_format=PolishedStory,
            )
        except ValidationError:
            # Its message quotes the draft, so neither it nor its traceback goes further.
            raise PolishError(self._unparsed()) from None
        except ModelUnavailable as exc:
            raise PolishError(str(exc)) from exc
        except Exception as exc:
            lines = str(exc).strip().splitlines()
            reason = lines[0] if lines else type(exc).__name__
            raise PolishError(f"{self._model}: {reason}") from exc

        record_anthropic(
            self._telemetry,
            response,
            command=self._command,
            run=self._run,
            model=self._model,
            started=started,
        )

        parsed = response.parsed_output
        if not isinstance(parsed, PolishedStory):
            raise PolishError(self._unparsed())

        return parsed

    def _unparsed(self) -> str:
        return f"{self._model} returned no structured output"
