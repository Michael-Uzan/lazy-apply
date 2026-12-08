"""Matching via the Claude API.

The only module that talks to Anthropic for matching. Unlike extraction --
once per posting, cached forever -- this call runs again whenever the evidence
or the facts change (see ``cache.py``), so it runs on the cheap
model. The work is also easier: the hard reading was done at extraction, and
this step reasons over a small, pre-retrieved pack rather than a raw posting.
"""

from __future__ import annotations

from time import perf_counter
from typing import Any

from lazyapply_core.config import DEFAULT_MAX_RETRIES, DEFAULT_REQUEST_TIMEOUT_S
from lazyapply_core.domain import EvidencePack, Profile
from lazyapply_core.evaluate.base import EvaluationError
from lazyapply_core.evaluate.prompts import MATCHING_SYSTEM, MATCHING_USER
from lazyapply_core.evaluate.render import render_facts, render_pack
from lazyapply_core.evaluate.schema import Judgment
from lazyapply_core.telemetry.base import NullTelemetry, Telemetry
from lazyapply_core.telemetry.providers import record_anthropic

DEFAULT_MODEL = "claude-haiku-4-5"

MAX_OUTPUT_TOKENS = 4000
"""One status, a few ids and one sentence per requirement. Smaller than
extraction's ceiling because the output is bounded by the requirement count,
and this call runs on every fit check."""


class ClaudeEvaluator:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
        client: Any | None = None,
        telemetry: Telemetry | None = None,
        command: str = "matching",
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

    def judge(self, pack: EvidencePack, profile: Profile) -> Judgment:
        prompt = MATCHING_USER.format(facts=render_facts(profile), pack=render_pack(pack))

        started = perf_counter()
        try:
            response = self._client.messages.parse(
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=MATCHING_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                output_format=Judgment,
            )
        except Exception as exc:
            raise EvaluationError(f"{self._model}: {exc}") from exc

        record_anthropic(
            self._telemetry,
            response,
            command=self._command,
            run=self._run,
            model=self._model,
            started=started,
        )

        parsed = response.parsed_output
        if not isinstance(parsed, Judgment):
            # A refusal, or a stop before the schema was satisfied. Passing
            # None onward would surface far away as an unrelated error.
            raise EvaluationError(f"{self._model} returned no structured output")
        return parsed


def _build_client(api_key: str | None, *, max_retries: int, request_timeout_s: float) -> Any:
    if not api_key:
        raise EvaluationError("ANTHROPIC_API_KEY is not set; add it to .env")

    import anthropic

    return anthropic.Anthropic(api_key=api_key, max_retries=max_retries, timeout=request_timeout_s)
