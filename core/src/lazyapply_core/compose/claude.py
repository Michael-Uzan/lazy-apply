"""Composing via the Claude API.

The only module that talks to Anthropic for composition. It runs on the cheap
model for the same reason matching does: the hard reading happened at
extraction, and each call here sees one position's worth of pre-selected
evidence rather than a raw posting.

``n`` calls per CV, not one: one per position plus one summary. That is the
design's granularity decision -- per position caches well and lets the bullets
within a job be written together, where per bullet repeats phrasing across
lines that cannot see each other and whole CV defeats the cache entirely,
since one edited evidence block would repay every line on the page.

Nothing here decides what goes on the page. The plan chose the positions, the
requirements and the evidence; the schema it returns carries no rank, no
budget and no employer. The model writes prose, code owns the facts.
"""

from __future__ import annotations

from collections.abc import Mapping
from time import perf_counter
from typing import Any, TypeVar

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.brief import render_position, render_summary
from lazyapply_core.compose.prompts import (
    POSITION_SYSTEM,
    POSITION_USER,
    SUMMARY_SYSTEM,
    SUMMARY_USER,
)
from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets
from lazyapply_core.domain import Evidence, PositionPlan, Profile, Role
from lazyapply_core.telemetry.base import NullTelemetry, Telemetry
from lazyapply_core.telemetry.providers import record_anthropic

DEFAULT_MODEL = "claude-haiku-4-5"

MAX_OUTPUT_TOKENS = 2000
"""One position's bullets, or one summary. Bounded by the position's entry
count rather than by the posting's length, and smaller than matching's
ceiling because the output is prose for a page that holds 55 lines in total.
"""

T = TypeVar("T")


class ClaudeComposer:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
        client: Any | None = None,
        telemetry: Telemetry | None = None,
        command: str = "composition",
        run: str = "",
    ) -> None:
        """
        Args:
            client: Pre-built SDK client. Injected by tests so the request
                shape is verified with no key and no network.
        """
        self._model = model
        self._client = client if client is not None else _build_client(api_key)
        self._telemetry = telemetry or NullTelemetry()
        self._command = command
        self._run = run

    def write_position(
        self,
        position: PositionPlan,
        *,
        evidence: Mapping[str, Evidence],
        profile: Profile,
        role: Role,
    ) -> PositionBullets:
        """The bullets under one employer or project.

        ``profile`` is unused: a bullet is written from the cited evidence and
        nothing else, and handing this call the hard facts would invite a line
        that leans on a date or a degree the position's evidence never
        mentions. It stays in the signature because it is in the ``Composer``
        protocol, which the summary call does need it for.
        """
        return self._call(
            system=POSITION_SYSTEM,
            prompt=POSITION_USER.format(
                brief=render_position(position, evidence=evidence, role=role)
            ),
            output_format=PositionBullets,
        )

    def write_summary(
        self,
        bullets: tuple[ComposedBullet, ...],
        *,
        role: Role,
        profile: Profile,
    ) -> ComposedSummary:
        """The opening paragraph, written after the bullets exist."""
        return self._call(
            system=SUMMARY_SYSTEM,
            prompt=SUMMARY_USER.format(brief=render_summary(bullets, role=role, profile=profile)),
            output_format=ComposedSummary,
        )

    def _call(self, *, system: str, prompt: str, output_format: type[T]) -> T:
        """One request, with telemetry and one failure mode.

        Shared by both calls because everything that differs between them --
        the system prompt, the brief, the schema -- is an argument, and
        everything that does not differ is the part worth having once:
        timing, the provider-error wrapper, and the refusal check.
        """
        started = perf_counter()
        try:
            response = self._client.messages.parse(
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_format=output_format,
            )
        except Exception as exc:
            raise CompositionError(f"{self._model}: {exc}") from exc

        record_anthropic(
            self._telemetry,
            response,
            command=self._command,
            run=self._run,
            model=self._model,
            started=started,
        )

        parsed = response.parsed_output
        if not isinstance(parsed, output_format):
            # A refusal, or a stop before the schema was satisfied. isinstance
            # rather than a None check: the wrong schema back would otherwise
            # reach compose.content as an object with no `bullets`.
            raise CompositionError(f"{self._model} returned no structured output")
        return parsed


def _build_client(api_key: str | None) -> Any:
    if not api_key:
        raise CompositionError("ANTHROPIC_API_KEY is not set; add it to .env")

    import anthropic

    return anthropic.Anthropic(api_key=api_key)
