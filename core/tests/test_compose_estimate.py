"""What a CV will cost, computed before anything is spent.

Pure arithmetic over the plan, so it is testable with no API call -- the same
property that makes ``verdict.py`` worth having as code rather than as a
prompt. The number it produces is a bound, not a forecast: a gate wants to
know the worst case, and ``lazyapply cost`` already reports what was actually
spent from the provider's own token counts.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lazyapply_core.compose.cache import BulletCache
from lazyapply_core.compose.estimate import estimate_cv_cost
from lazyapply_core.compose.keys import position_key
from lazyapply_core.models import output_cap

MODEL = "claude-haiku-4-5"


def run(fixtures: dict[str, Any], *, model: str = MODEL, cache: BulletCache | None = None) -> Any:
    return estimate_cv_cost(
        fixtures["plan"],
        evidence=fixtures["by_id"],
        role=fixtures["role"],
        profile=fixtures["profile"],
        model=model,
        cache=cache,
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

    def test_the_estimate_counts_the_room_for_thinking(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a bound under what a call may really write: a version that
        always thinks has a higher cap, and ``--max-spend`` would let through
        a run that can cost more than the limit."""
        from lazyapply_core.compose.claude import MAX_OUTPUT_TOKENS

        estimate = run(content_fixtures, model="claude-haiku-5-5")

        assert estimate.output_tokens == estimate.calls * output_cap(
            "claude-haiku-5-5", MAX_OUTPUT_TOKENS
        )
        assert estimate.output_tokens > run(content_fixtures).output_tokens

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
    def test_an_unpriced_model_has_no_worst_case(self, content_fixtures: dict[str, Any]) -> None:
        """Catches an estimate that treats an unknown model as free, or that
        raises and so stops a CV nobody set a limit on. ``compose_cv`` refuses
        a limit it cannot check; see ``test_compose_repair``."""
        estimate = run(content_fixtures, model="claude-not-a-real-model")

        assert estimate.worst_case_usd is None
        assert estimate.summary() == f"{estimate.calls} calls, no known price"

    def test_the_fake_composer_costs_nothing(self, content_fixtures: dict[str, Any]) -> None:
        """``fake`` is in FREE_MODELS because it makes no request. Catches an
        estimate that raises UnknownModelError on the offline path, which
        would make every --fake run refuse to start."""
        estimate = run(content_fixtures, model="fake")

        assert estimate.worst_case_usd == 0.0
        assert estimate.calls > 0


class TestTheCacheIsPricedOut:
    """Cached positions are free, so the bound must not charge for them.

    The estimate gates ``--max-spend`` and is the figure the CLI prints, so
    pricing every position on a run that will only call the model for one of
    them is not a conservative bound -- it is a gate that refuses a run
    costing a fraction of what it was told.
    """

    def test_a_fully_cached_plan_prices_only_the_summary(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches an estimate that ignores the cache it was handed. The
        bullet cache cannot make a run free on its own -- the summary is
        always written -- so the floor is one call, not zero."""
        cache = _seeded(content_fixtures, tmp_path)

        estimate = run(content_fixtures, cache=cache)

        assert estimate.calls == 1

    def test_a_partly_cached_plan_prices_only_the_misses(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """The case a second role sharing one employer actually produces.
        Catches an all-or-nothing check -- "is anything cached" rather than
        "which positions are" -- which would price a partial hit as cold."""
        plan = content_fixtures["plan"]
        assert len(plan.positions) > 1, "the fixture must cover more than one position"
        cache = _seeded(content_fixtures, tmp_path, positions=plan.positions[:1])

        estimate = run(content_fixtures, cache=cache)

        assert estimate.calls == len(plan.positions)

    def test_a_cached_position_costs_no_input_tokens_either(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches an estimate that drops the call from the count but still
        renders its brief into the token total -- the headline count would
        read right while the dollar figure stayed cold."""
        cold = run(content_fixtures)
        warm = run(content_fixtures, cache=_seeded(content_fixtures, tmp_path))

        assert warm.input_tokens < cold.input_tokens
        assert warm.worst_case_usd < cold.worst_case_usd

    def test_no_cache_prices_every_position(self, content_fixtures: dict[str, Any]) -> None:
        """``cache=None`` is the default and must behave exactly as before.
        Catches a change that made the cache mandatory."""
        estimate = run(content_fixtures, cache=None)

        assert estimate.calls == len(content_fixtures["plan"].positions) + 1


def _seeded(fixtures: dict[str, Any], directory: Path, positions: Any = None) -> BulletCache:
    """A cache already holding the bullets for ``positions``.

    Seeded through ``position_key`` rather than with hand-written filenames,
    so the test cannot pass against an estimate that computes its keys some
    other way.
    """
    cache = BulletCache(directory)
    for position in positions if positions is not None else fixtures["plan"].positions:
        key = position_key(position, by_id=fixtures["by_id"], model_id=MODEL)
        cache.put(key, fixtures["bullets"][position.position_id])

    return cache
