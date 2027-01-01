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

from lazyapply_core.domain import EvidencePack, Profile
from lazyapply_core.evaluate.base import EvaluationError
from lazyapply_core.evaluate.prompts import MATCHING_SYSTEM, MATCHING_USER
from lazyapply_core.evaluate.render import render_facts, render_pack
from lazyapply_core.evaluate.schema import Judgment
from lazyapply_core.llm import ask
from lazyapply_core.llm.base import ModelUnavailable
from lazyapply_core.models import VERSIONS, ModelJob
from lazyapply_core.telemetry.base import NullTelemetry, Telemetry
from lazyapply_core.telemetry.providers import record_anthropic

DEFAULT_MODEL = VERSIONS["sonnet"]

MAX_OUTPUT_TOKENS = 4000
"""One status, a few ids and one sentence per requirement. Smaller than
extraction's ceiling because the output is bounded by the requirement count,
and this call runs on every fit check."""


class ClaudeEvaluator:
    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        client: Any,
        telemetry: Telemetry | None = None,
        command: str = "matching",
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

    def judge(self, pack: EvidencePack, profile: Profile) -> Judgment:
        prompt = MATCHING_USER.format(facts=render_facts(profile), pack=render_pack(pack))

        started = perf_counter()
        try:
            response = ask(
                self._client,
                job=ModelJob.JUDGE,
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=MATCHING_SYSTEM,
                prompt=prompt,
                output_format=Judgment,
            )
        except ModelUnavailable as exc:
            raise EvaluationError(str(exc)) from exc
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
