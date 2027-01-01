"""What a CV will cost, before any of it is spent.

The call count is not a model's choice. It is one call per position the
cache does not already hold, plus one for the summary -- fixed by code before
the first request, which is why this question can be answered once up front
and the run refused, rather than re-checked before every call the way an
agent whose model picks its own next step has to.

The cache is priced out rather than ignored. A bound that charged for
positions the run will never compose is not conservative, it is wrong in the
direction that matters: this figure gates ``--max-spend``, so an estimate
blind to the cache refuses runs costing a fraction of what it quoted, and
prints a cold price over a warm run.

Worst case, not a range. Every call is priced as though it filled
``MAX_OUTPUT_TOKENS``, because a gate wants a bound: the decision it informs
is whether to start. A "typical" figure would need an output-length
multiplier nobody here has measured, and ``lazyapply cost`` already reports
what was really spent, from the provider's own token counts.

The bound is loose, and loose in a knowable direction. Measured on the
example profile: four calls, 2817 input tokens against an assumed 8000 of
output, so output is roughly three quarters of the $0.0428 it reports. A CV
whose bullets come back at a few hundred tokens each -- which is what a
one-page page means -- really costs a fraction of that. The number is a
ceiling to refuse against, never a forecast to quote.

Input tokens come from ``embed.tokens.estimate_tokens`` -- characters over
four, described there as "rough on purpose … answers cents or dollars before
spending". That is the right precision for this: an estimate accurate to the
token would cost a tokeniser dependency to decide the same thing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from lazyapply_core.compose.brief import render_position, render_summary
from lazyapply_core.compose.cache import BulletCache
from lazyapply_core.compose.claude import MAX_OUTPUT_TOKENS
from lazyapply_core.compose.keys import position_key
from lazyapply_core.compose.prompts import POSITION_SYSTEM, SUMMARY_SYSTEM
from lazyapply_core.domain import Evidence, PositionPlan, Profile, Role, SelectionPlan
from lazyapply_core.embed.tokens import estimate_tokens
from lazyapply_core.telemetry.pricing import cost_usd, has_price


@dataclass(frozen=True)
class CostEstimate:
    """The bound on one ``cv`` run."""

    calls: int
    input_tokens: int

    output_tokens: int
    """The worst case: every call filling its output ceiling."""

    worst_case_usd: float | None
    """``None`` for a model with no known price. Never zero: a gate would wave
    through exactly the run worth stopping."""

    def summary(self) -> str:
        """One line, for the CLI.

        Four decimals. The measured worst case for the example profile is
        $0.0428 on Haiku, so four is enough to read and enough to see move;
        the offline path prints $0.0000, which is the truth.
        """
        plural = "s" if self.calls != 1 else ""
        usd = self.worst_case_usd
        price = "no known price" if usd is None else f"up to ${usd:.4f}"

        return f"{self.calls} call{plural}, {price}"


def estimate_cv_cost(
    plan: SelectionPlan,
    *,
    evidence: Mapping[str, Evidence],
    role: Role,
    profile: Profile,
    model: str,
    cache: BulletCache | None = None,
) -> CostEstimate:
    """Price the calls ``compose_cv`` is about to make.

    Args:
        cache: composed bullets already on disk. Positions it holds are
            priced at nothing, because ``compose_node`` will serve them
            without a request. ``None`` prices every position.

    The system prompt is counted with each brief because it is sent with each
    brief -- there is no prompt caching here, every system prompt being well
    under the 2048-token minimum cacheable prefix on Haiku models.

    The summary's brief is rendered from no bullets, because the bullets do
    not exist when this runs. That understates one call's input by the length
    of the lines it will be shown. Its own output ceiling dominates, so the
    bound still holds -- though note the understatement is proportionally
    larger on a warm run, where the summary may be the only call priced.

    The cache is consulted with the same ``position_key`` ``compose_node``
    uses, so a key either module computes differently shows up as an estimate
    that disagrees with the calls actually made, rather than as silence.

    A model with no published price still gets an estimate, with no worst case
    in it: the calls can be counted, and only a spend limit needs the price.
    """
    briefs = [
        POSITION_SYSTEM + render_position(position, evidence=evidence, role=role)
        for position in plan.positions
        if not _is_cached(position, evidence=evidence, model=model, cache=cache)
    ]
    summary_brief = render_summary((), role=role, profile=profile, opening=plan.summary_opening)
    briefs.append(SUMMARY_SYSTEM + summary_brief)

    calls = len(briefs)
    input_tokens = estimate_tokens(briefs)
    output_tokens = calls * MAX_OUTPUT_TOKENS

    worst_case = (
        cost_usd(model, input_tokens=input_tokens, output_tokens=output_tokens)
        if has_price(model)
        else None
    )

    return CostEstimate(
        calls=calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        worst_case_usd=worst_case,
    )


def _is_cached(
    position: PositionPlan,
    *,
    evidence: Mapping[str, Evidence],
    model: str,
    cache: BulletCache | None,
) -> bool:
    """Whether ``compose_node`` will serve this position without a request."""
    if cache is None:
        return False

    key = position_key(position, by_id=dict(evidence), model_id=model)

    return cache.get(key) is not None
