"""Roughly what a piece of composed prose cost to write.

Read when a cache serves it instead. Both caches are asked the same question,
so the arithmetic lives once. Estimates, because no request was made; see
``embed.tokens`` for the precision.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from lazyapply_core.compose.brief import render_position, render_summary
from lazyapply_core.compose.prompts import POSITION_SYSTEM, SUMMARY_SYSTEM
from lazyapply_core.compose.schema import ComposedSummary, PositionBullets
from lazyapply_core.domain import Evidence, PositionPlan, Profile, Role
from lazyapply_core.embed.tokens import estimate_tokens, schema_text


@dataclass(frozen=True)
class Tokens:
    input: int
    output: int


def position_tokens(
    position: PositionPlan,
    written: PositionBullets,
    *,
    evidence: Mapping[str, Evidence],
    role: Role,
) -> Tokens:
    """One position's call."""
    brief = render_position(position, evidence=evidence, role=role)
    sent = [POSITION_SYSTEM, brief, schema_text(PositionBullets)]

    return Tokens(estimate_tokens(sent), estimate_tokens([written.model_dump_json()]))


def summary_tokens(
    bullets: Mapping[str, PositionBullets],
    summary: str,
    *,
    role: Role,
    profile: Profile,
    opening: str = "",
) -> Tokens:
    """The summary's call, shown every bullet."""
    lines = tuple(bullet for written in bullets.values() for bullet in written.bullets)
    brief = render_summary(lines, role=role, profile=profile, opening=opening)
    sent = [SUMMARY_SYSTEM, brief, schema_text(ComposedSummary)]

    return Tokens(estimate_tokens(sent), estimate_tokens([summary]))
