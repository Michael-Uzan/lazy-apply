"""Requirement extraction via the Claude API.

The only module that talks to Anthropic for extraction. Structured outputs
mean the result arrives as a validated model rather than JSON that has to be
parsed and hoped over.
"""

from __future__ import annotations

from time import perf_counter
from typing import Any

from lazyapply_core.embed.tokens import estimate_tokens, schema_text
from lazyapply_core.llm import ask
from lazyapply_core.llm.base import ModelUnavailable
from lazyapply_core.models import VERSIONS, ModelJob, reading_tag
from lazyapply_core.retrieve.base import ExtractionError
from lazyapply_core.retrieve.prompts import EXTRACTION_SYSTEM, EXTRACTION_USER
from lazyapply_core.retrieve.schema import ExtractedRole
from lazyapply_core.telemetry import Run
from lazyapply_core.telemetry.base import NullTelemetry, Telemetry
from lazyapply_core.telemetry.providers import record_anthropic

DEFAULT_MODEL = VERSIONS["opus"]

MAX_OUTPUT_TOKENS = 8000
"""Headroom for a long posting: 12 requirements with restated text and ids.
Generous because truncation here loses requirements silently -- the schema
would still validate, just with fewer entries than the posting has."""


class ClaudeExtractor:
    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        client: Any,
        telemetry: Telemetry | None = None,
        command: str = "extraction",
        run: str = "",
    ) -> None:
        """
        Args:
            client: Anything with the SDK's ``messages.parse`` -- the
                Anthropic client or a ``ClaudeCodeClient``, from
                ``llm.build_client``. Tests inject a stub, so the request shape
                is verified with no key and no network.
        """
        self._model = model
        self._client = client
        self._telemetry = telemetry or NullTelemetry()
        self._command = command
        self._run = run
        self._saved = Run(telemetry=self._telemetry, command=command, id=run)

    @property
    def cache_tag(self) -> str:
        return reading_tag(self._model)

    def reused(self, role_text: str, result: ExtractedRole) -> None:
        sent = [
            EXTRACTION_SYSTEM,
            EXTRACTION_USER.format(role_text=role_text),
            schema_text(ExtractedRole),
        ]
        self._saved.record_hit(
            self._model,
            input_tokens=estimate_tokens(sent),
            output_tokens=estimate_tokens([result.model_dump_json()]),
        )

    def extract(self, role_text: str) -> ExtractedRole:
        started = perf_counter()
        try:
            response = ask(
                self._client,
                job=ModelJob.READ,
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=EXTRACTION_SYSTEM,
                prompt=EXTRACTION_USER.format(role_text=role_text),
                output_format=ExtractedRole,
            )
        except ModelUnavailable as exc:
            raise ExtractionError(str(exc)) from exc
        except Exception as exc:
            raise ExtractionError(f"{self._model}: {exc}") from exc

        record_anthropic(
            self._telemetry,
            response,
            command=self._command,
            run=self._run,
            model=self._model,
            started=started,
        )

        parsed = response.parsed_output
        if not isinstance(parsed, ExtractedRole):
            # A refusal or a stop before the schema was satisfied. Passing
            # None onward would surface far away as an unrelated error.
            raise ExtractionError(f"{self._model} returned no structured output")
        return parsed
