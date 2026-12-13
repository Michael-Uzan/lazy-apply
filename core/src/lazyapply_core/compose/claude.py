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

from lazyapply_core.compose.base import CompositionError, ProjectDigest
from lazyapply_core.compose.brief import (
    render_pick,
    render_position,
    render_ranking,
    render_summary,
)
from lazyapply_core.compose.prompts import (
    PICK_SYSTEM,
    PICK_USER,
    POSITION_SYSTEM,
    POSITION_USER,
    RANK_SYSTEM,
    RANK_USER,
    RETRY_FEEDBACK,
    SUMMARY_SYSTEM,
    SUMMARY_USER,
)
from lazyapply_core.compose.revise_brief import render_bullet_revision, render_summary_revision
from lazyapply_core.compose.revise_prompts import (
    REVISE_BULLET_SYSTEM,
    REVISE_SUMMARY_SYSTEM,
    REVISE_USER,
    bullet_system,
)
from lazyapply_core.compose.schema import (
    ComposedBullet,
    ComposedSummary,
    PickedTitle,
    PositionBullets,
    RankedProjects,
)
from lazyapply_core.config import DEFAULT_MAX_RETRIES, DEFAULT_REQUEST_TIMEOUT_S
from lazyapply_core.domain import Evidence, Move, PositionPlan, Profile, Role
from lazyapply_core.telemetry.base import NullTelemetry, Telemetry
from lazyapply_core.telemetry.providers import record_anthropic

DEFAULT_MODEL = "claude-haiku-4-5"

MAX_OUTPUT_TOKENS = 2000
"""One position's bullets, or one summary. Bounded by the position's entry
count rather than by the posting's length, and smaller than matching's
ceiling because the output is prose for a page that holds 55 lines in total.
"""

T = TypeVar("T")


class _SchemaError(CompositionError):
    """The model answered, but not in the shape that was asked for.

    A ``CompositionError`` to every caller -- nothing outside this module
    knows or needs this type. It exists only so ``_call`` can retry the one
    failure a second ask might fix, without also retrying a provider fault
    the SDK has already exhausted its own retries on.
    """


class ClaudeComposer:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
        client: Any | None = None,
        telemetry: Telemetry | None = None,
        command: str = "composition",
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

    @property
    def model_id(self) -> str:
        return self._model

    def pick_title(self, role: Role, titles: tuple[str, ...]) -> PickedTitle:
        return self._call(
            system=PICK_SYSTEM,
            prompt=PICK_USER.format(brief=render_pick(role, titles)),
            output_format=PickedTitle,
        )

    def rank_projects(self, role: Role, candidates: tuple[ProjectDigest, ...]) -> RankedProjects:
        """The candidates in order of fit. Ids are checked by ``compose.rank``."""
        return self._call(
            system=RANK_SYSTEM,
            prompt=RANK_USER.format(brief=render_ranking(role, candidates)),
            output_format=RankedProjects,
        )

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
        opening: str = "",
    ) -> ComposedSummary:
        """The opening paragraph, written after the bullets exist."""
        return self._call(
            system=SUMMARY_SYSTEM,
            prompt=SUMMARY_USER.format(
                brief=render_summary(bullets, role=role, profile=profile, opening=opening)
            ),
            output_format=ComposedSummary,
        )

    def revise_bullet(
        self,
        move: Move,
        *,
        text: str,
        requirement_id: str,
        budget: str,
        cited: tuple[Evidence, ...],
        term: str | None,
        role: Role,
    ) -> ComposedBullet:
        """One bullet again, as the move asks. The system prompt is the move."""
        brief = render_bullet_revision(
            text=text, requirement_id=requirement_id, cited=cited, term=term, role=role
        )

        return self._call(
            system=_bullet_system(move, budget),
            prompt=REVISE_USER.format(brief=brief),
            output_format=ComposedBullet,
        )

    def revise_summary(
        self,
        move: Move,
        *,
        text: str,
        bullets: tuple[ComposedBullet, ...],
        term: str | None,
        role: Role,
        profile: Profile,
        opening: str = "",
    ) -> ComposedSummary:
        """The summary again, as the move asks."""
        brief = render_summary_revision(
            text=text, bullets=bullets, term=term, role=role, profile=profile, opening=opening
        )

        return self._call(
            system=_system(REVISE_SUMMARY_SYSTEM, move),
            prompt=REVISE_USER.format(brief=brief),
            output_format=ComposedSummary,
        )

    def _call(self, *, system: str, prompt: str, output_format: type[T]) -> T:
        """One request, retried once if the schema comes back unsatisfied.

        Shared by both calls because everything that differs between them --
        the system prompt, the brief, the schema -- is an argument, and
        everything that does not differ is the part worth having once:
        timing, the provider-error wrapper, the refusal check, and now the
        retry.

        Bounded at one for the same reason ``REPAIR_LIMIT`` is: a model that
        could not satisfy the schema when told what was wrong with its last
        attempt will not satisfy it on a third ask. The retry earns its place
        only because the sunk cost is already paid -- a CV dying on its fourth
        position has already paid for the first three.

        Only a schema failure is retried, which is what ``_SchemaError``
        exists to say. A provider fault has already been retried
        ``max_retries`` times with backoff inside the SDK before it reached
        here, so trying again would spend one more request to learn the same
        thing -- and re-sending a prompt because the network failed is asking
        a question nobody rejected. Separating them needs no knowledge of the
        SDK's exception types: the only failure this module raises *itself* is
        the one from the ``isinstance`` guard, so that is the one that gets
        its own type.
        """
        try:
            return self._attempt(system=system, prompt=prompt, output_format=output_format)
        except _SchemaError:
            return self._attempt(
                system=system, prompt=prompt + RETRY_FEEDBACK, output_format=output_format
            )

    def _attempt(self, *, system: str, prompt: str, output_format: type[T]) -> T:
        """One request, with telemetry and one failure mode."""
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
            raise _SchemaError(f"{self._model} returned no structured output")
        return parsed


def _system(table: Mapping[Move, str], move: Move) -> str:
    """The summary prompt for ``move``, or an error naming it."""
    _require_prompt(table, move)

    return table[move]


def _bullet_system(move: Move, budget: str) -> str:
    """The bullet prompt for ``move`` at this line's budget."""
    _require_prompt(REVISE_BULLET_SYSTEM, move)

    return bullet_system(move, budget)


def _require_prompt(table: Mapping[Move, str], move: Move) -> None:
    """A move with no prompt is ``DROP`` or a pair ``Revision`` would not have
    built; raising says so, where a KeyError would say only the word."""
    if move not in table:
        raise CompositionError(f"{move.value} has no prompt: it asks nothing of a model")


def _build_client(api_key: str | None, *, max_retries: int, request_timeout_s: float) -> Any:
    if not api_key:
        raise CompositionError("ANTHROPIC_API_KEY is not set; add it to .env")

    import anthropic

    return anthropic.Anthropic(api_key=api_key, max_retries=max_retries, timeout=request_timeout_s)
