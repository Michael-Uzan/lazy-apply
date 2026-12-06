"""What a CV will cost, computed before anything is spent.

Pure arithmetic over the plan, so it is testable with no API call -- the same
property that makes ``verdict.py`` worth having as code rather than as a
prompt. The number it produces is a bound, not a forecast: a gate wants to
know the worst case, and ``lazyapply cost`` already reports what was actually
spent from the provider's own token counts.
"""

from __future__ import annotations

from typing import Any

import pytest

from lazyapply_core.compose.estimate import estimate_cv_cost
from lazyapply_core.telemetry.pricing import UnknownModelError

MODEL = "claude-haiku-4-5"


def run(fixtures: dict[str, Any], *, model: str = MODEL) -> Any:
    return estimate_cv_cost(
        fixtures["plan"],
        evidence=fixtures["by_id"],
        role=fixtures["role"],
        profile=fixtures["profile"],
        model=model,
    )


class TestTheCallCount:
    def test_one_call_per_position_plus_the_summary(self, content_fixtures: dict[str, Any]) -> None:
        """The composer makes n+1 calls: one per position, one summary.
        Catches an estimate that counts positions and forgets the summary --
        on a two-position CV that under-reports by a third, and the summary is
        the one call whose output cannot be trimmed."""
        estimate = run(content_fixtures)

        assert estimate.calls == len(content_fixtures["plan"].positions) + 1

    def test_the_estimate_is_positive_and_priced(self, content_fixtures: dict[str, Any]) -> None:
        """Catches an estimate that returns zero -- by pricing a model in
        FREE_MODELS, or by summing an empty list of briefs. A gate that always
        reports $0 lets everything through while looking like it works."""
        estimate = run(content_fixtures)

        assert estimate.input_tokens > 0
        assert estimate.worst_case_usd > 0


class TestTheArithmetic:
    def test_output_tokens_are_the_worst_case_for_every_call(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """A bound, not a guess: every call is assumed to fill
        MAX_OUTPUT_TOKENS. Catches an estimate that prices one call's output
        and multiplies nothing, which under-reports by the call count."""
        from lazyapply_core.compose.claude import MAX_OUTPUT_TOKENS

        estimate = run(content_fixtures)

        assert estimate.output_tokens == estimate.calls * MAX_OUTPUT_TOKENS

    def test_a_longer_plan_costs_more(self, content_fixtures: dict[str, Any]) -> None:
        """Catches an estimate that ignores the brief and charges a constant
        per call. It would price a one-bullet position the same as a
        six-bullet one, and seeing that difference is the entire point."""
        plan = content_fixtures["plan"]
        assert len(plan.positions) >= 2, "the fixture must have two positions"

        smaller = plan.model_copy(update={"positions": plan.positions[:1]})
        full = run(content_fixtures)
        trimmed = estimate_cv_cost(
            smaller,
            evidence=content_fixtures["by_id"],
            role=content_fixtures["role"],
            profile=content_fixtures["profile"],
            model=MODEL,
        )

        assert trimmed.calls < full.calls
        assert trimmed.worst_case_usd < full.worst_case_usd

    def test_the_summary_reads_as_one_line(self, content_fixtures: dict[str, Any]) -> None:
        """The CLI prints this. Catches a summary that formats the cost with
        too few decimals and reads as "$0.00" on every real CV -- a gate the
        user cannot see the value of is a gate they turn off."""
        estimate = run(content_fixtures)

        line = estimate.summary()

        assert f"{estimate.calls} calls" in line
        assert line.count("$") == 1
        assert "0.0000" not in line


class TestUnknownModels:
    def test_an_unpriced_model_raises(self, content_fixtures: dict[str, Any]) -> None:
        """Catches an estimate that treats an unknown model as free. The cost
        report already refuses to guess; a spend gate that silently prices a
        newly-configured model at $0 would wave through exactly the run worth
        stopping."""
        with pytest.raises(UnknownModelError):
            run(content_fixtures, model="claude-not-a-real-model")

    def test_the_fake_composer_costs_nothing(self, content_fixtures: dict[str, Any]) -> None:
        """``fake`` is in FREE_MODELS because it makes no request. Catches an
        estimate that raises UnknownModelError on the offline path, which
        would make every --fake run refuse to start."""
        estimate = run(content_fixtures, model="fake")

        assert estimate.worst_case_usd == 0.0
        assert estimate.calls > 0
