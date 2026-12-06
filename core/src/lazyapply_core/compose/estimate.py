"""What a CV will cost, before any of it is spent.

The call count is not a model's choice. It is ``len(plan.positions) + 1``,
fixed by code before the first request, which is why this question can be
answered once up front and the run refused -- rather than re-checked before
every call, the way an agent whose model picks its own next step has to.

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
from lazyapply_core.compose.claude import MAX_OUTPUT_TOKENS
from lazyapply_core.compose.prompts import POSITION_SYSTEM, SUMMARY_SYSTEM
from lazyapply_core.domain import Evidence, Profile, Role, SelectionPlan
from lazyapply_core.embed.tokens import estimate_tokens
from lazyapply_core.telemetry.pricing import cost_usd


@dataclass(frozen=True)
class CostEstimate:
    """The bound on one ``cv`` run."""

    calls: int
    input_tokens: int

    output_tokens: int
    """The worst case: every call filling its output ceiling."""

    worst_case_usd: float

    def summary(self) -> str:
        """One line, for the CLI.

        Four decimals. The measured worst case for the example profile is
        $0.0428 on Haiku, so four is enough to read and enough to see move;
        the offline path prints $0.0000, which is the truth.
        """
        plural = "s" if self.calls != 1 else ""
        return f"{self.calls} call{plural}, up to ${self.worst_case_usd:.4f}"


def estimate_cv_cost(
    plan: SelectionPlan,
    *,
    evidence: Mapping[str, Evidence],
    role: Role,
    profile: Profile,
    model: str,
) -> CostEstimate:
    """Price the calls ``compose_cv`` is about to make.

    The system prompt is counted with each brief because it is sent with each
    brief -- there is no prompt caching here, every system prompt being well
    under the 2048-token minimum cacheable prefix on Haiku models.

    The summary's brief is rendered from no bullets, because the bullets do
    not exist when this runs. That understates one call's input by the length
    of the lines it will be shown. It is one call out of ``n + 1`` and its own
    output ceiling dominates, so the bound still holds.

    Raises:
        UnknownModelError: if ``model`` has no published price. Deliberate: a
            spend gate that priced an unrecognised model at zero would wave
            through exactly the run worth stopping.
    """
    briefs = [
        POSITION_SYSTEM + render_position(position, evidence=evidence, role=role)
        for position in plan.positions
    ]
    briefs.append(SUMMARY_SYSTEM + render_summary((), role=role, profile=profile))

    calls = len(briefs)
    input_tokens = estimate_tokens(briefs)
    output_tokens = calls * MAX_OUTPUT_TOKENS

    return CostEstimate(
        calls=calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        worst_case_usd=cost_usd(model, input_tokens=input_tokens, output_tokens=output_tokens),
    )
