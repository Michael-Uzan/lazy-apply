"""Requirement extraction via the Claude API.

The only module that talks to Anthropic for extraction. Structured outputs
mean the result arrives as a validated model rather than JSON that has to be
parsed and hoped over.
"""

from __future__ import annotations

from time import perf_counter
from typing import Any

from lazyapply_core.config import DEFAULT_MAX_RETRIES, DEFAULT_REQUEST_TIMEOUT_S
from lazyapply_core.embed.tokens import estimate_tokens, schema_text
from lazyapply_core.retrieve.base import ExtractionError
from lazyapply_core.retrieve.prompts import EXTRACTION_SYSTEM, EXTRACTION_USER
from lazyapply_core.retrieve.schema import ExtractedRole
from lazyapply_core.telemetry import Run
from lazyapply_core.telemetry.base import NullTelemetry, Telemetry
from lazyapply_core.telemetry.providers import record_anthropic

DEFAULT_MODEL = "claude-opus-5"

MAX_OUTPUT_TOKENS = 8000
"""Headroom for a long posting: 12 requirements with restated text and ids.
Generous because truncation here loses requirements silently -- the schema
would still validate, just with fewer entries than the posting has."""


class ClaudeExtractor:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
        client: Any | None = None,
        telemetry: Telemetry | None = None,
        command: str = "extraction",
        max_retries: int = DEFAULT_MAX_RETRIES,
        request_timeout_s: float = DEFAULT_REQUEST_TIMEOUT_S,
        run: str = "",
    ) -> None:
        """
        Args:
            client: Pre-built SDK client. Injected by tests so the request
                shape is verified with no key and no network.
        """
        self._model = model
        self._client = (
            client
            if client is not None
            else _build_client(
                api_key, max_retries=max_retries, request_timeout_s=request_timeout_s
            )
        )
        self._telemetry = telemetry or NullTelemetry()
        self._command = command
        self._run = run
        self._saved = Run(telemetry=self._telemetry, command=command, id=run)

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
            response = self._client.messages.parse(
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=EXTRACTION_SYSTEM,
                messages=[{"role": "user", "content": EXTRACTION_USER.format(role_text=role_text)}],
                output_format=ExtractedRole,
            )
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


def _build_client(api_key: str | None, *, max_retries: int, request_timeout_s: float) -> Any:
    if not api_key:
        raise ExtractionError("ANTHROPIC_API_KEY is not set; add it to .env")

    import anthropic

    return anthropic.Anthropic(api_key=api_key, max_retries=max_retries, timeout=request_timeout_s)
