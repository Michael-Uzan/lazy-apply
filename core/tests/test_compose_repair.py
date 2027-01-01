"""The repair cycle: one bounded retry, then an honest failure.

Every test here drives the compiled graph through ``compose_cv``, because the
cycle is wiring -- the verifiers and the composer are each tested on their
own, and a test that called them directly would pass against a graph with the
conditional edge missing.
"""

from typing import Any

import pytest

from conftest import NOW
from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.pipeline import compose_cv
from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets


class BadThenGood(FakeComposer):
    """Writes an ungrounded line first, a grounded one on the retry.

    The shape the repair cycle exists for: a model that got one position
    wrong and gets it right when told what was wrong.
    """

    def __init__(self, *, bad_rounds: int = 1) -> None:
        super().__init__()
        self._bad_rounds = bad_rounds
        self.seen: list[str] = []

    def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
        self.seen.append(position.position_id)
        written = super().write_position(position, **kwargs)
        if self.positions > self._bad_rounds:
            return written
        return PositionBullets(
            bullets=[
                ComposedBullet(
                    requirement_id=bullet.requirement_id,
                    evidence_ids=["ev_test__invented"],
                    text=bullet.text,
                )
                for bullet in written.bullets
            ]
        )


class AlwaysBad(FakeComposer):
    """Never grounded. Proves the bound, not the recovery."""

    def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
        written = super().write_position(position, **kwargs)
        return PositionBullets(
            bullets=[
                ComposedBullet(
                    requirement_id=bullet.requirement_id,
                    evidence_ids=["ev_test__invented"],
                    text=bullet.text,
                )
                for bullet in written.bullets
            ]
        )


class InventsASpan(FakeComposer):
    """Claims its own duration in the first ``bad_rounds`` summaries."""

    def __init__(self, *, bad_rounds: int) -> None:
        super().__init__()
        self._bad_rounds = bad_rounds

    def write_summary(self, bullets: Any, **kwargs: Any) -> ComposedSummary:
        written = super().write_summary(bullets, **kwargs)
        if self.summaries > self._bad_rounds:
            return written

        return ComposedSummary(text="across nine years.")


def inputs(fixtures: dict[str, Any]) -> dict[str, Any]:
    return {
        "report": fixtures["report"],
        "role": fixtures["role"],
        "profile": fixtures["profile"],
        "evidence": {ev.evidence_id: ev for ev in fixtures["evidence"]},
        "now": NOW,
    }


class TestTheHappyPath:
    def test_clean_content_never_reaches_repair(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """The common case must cost nothing extra. Catches a cycle that
        always runs one repair round, which would double the bill."""
        composer = FakeComposer()
        result = compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert result.repairs == 0
        assert composer.positions == len(result.plan.positions)


class TestRepair:
    def test_a_failing_position_is_recomposed_and_the_cv_ships(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The cycle working. Catches a verify node wired straight to render,
        which would ship an ungrounded CV."""
        composer = BadThenGood()
        result = compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert result.repairs == 1
        assert result.rendered.page_count == 1

    def test_only_the_failing_positions_are_recomposed(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The saving the per-position granularity exists for, and the reason
        Violation carries a position_id. Catches a repair that clears the
        whole bullets dict, which would pay for every position to fix one."""

        class OneBadPosition(FakeComposer):
            def __init__(self) -> None:
                super().__init__()
                self.bad = ""
                self.seen: list[str] = []

            def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
                self.seen.append(position.position_id)
                written = super().write_position(position, **kwargs)
                if not self.bad:
                    self.bad = position.position_id
                if position.position_id == self.bad and self.seen.count(self.bad) == 1:
                    return PositionBullets(
                        bullets=[
                            ComposedBullet(
                                requirement_id=b.requirement_id,
                                evidence_ids=["ev_test__invented"],
                                text=b.text,
                            )
                            for b in written.bullets
                        ]
                    )
                return written

        composer = OneBadPosition()
        compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        recomposed = [pid for pid in composer.seen if composer.seen.count(pid) > 1]
        assert set(recomposed) == {composer.bad}

    def test_the_summary_is_rewritten_after_a_repair(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The summary is written from the bullets. Repairing a position and
        keeping the old summary leaves the page introducing content it no
        longer carries. Catches a repair edge that routes back to assemble
        instead of to compose."""
        composer = BadThenGood()
        compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert composer.summaries == 2


class TestTheBound:
    def test_a_second_failure_is_a_hard_failure(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """ "Exhausting either counter is a hard failure with a readable
        reason, not a silently worse CV." Catches retry-until-success, which
        on a model that cannot ground its claims spends money forever."""
        with pytest.raises(CompositionError, match="could not be grounded"):
            compose_cv(composer=AlwaysBad(), **inputs(fit_fixtures_strong))

    def test_the_failure_names_what_was_wrong(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """The user has to be able to act on it. Catches a bare "composition
        failed"."""
        with pytest.raises(CompositionError, match="ev_test__invented"):
            compose_cv(composer=AlwaysBad(), **inputs(fit_fixtures_strong))

    def test_exactly_two_rounds_are_spent_before_giving_up(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """One original round and one repair. The summary is written once per
        round, so its call count *is* the round count. Catches an off-by-one
        that buys a third round, and one that never repairs at all."""
        composer = AlwaysBad()
        with pytest.raises(CompositionError):
            compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert composer.summaries == 2


class TestPostTrimCoverage:
    def test_a_trim_that_drops_the_last_covering_bullet_fails_the_run(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The gap the design does not name: content verification runs before
        render, and trim drops bullets after it. Rank makes this unlikely --
        must-have STRONG is rank 0 and dropped last -- but a CV whose verdict
        the page no longer justifies must never ship. Catches a graph that
        ends at render.

        Driven by an over-long composer, so the trim loop really runs rather
        than being simulated.
        """

        class Verbose(FakeComposer):
            def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
                written = super().write_position(position, **kwargs)
                return PositionBullets(
                    bullets=[
                        ComposedBullet(
                            requirement_id=b.requirement_id,
                            evidence_ids=b.evidence_ids,
                            text=(b.text + " ") * 40,
                        )
                        for b in written.bullets
                    ]
                )

        with pytest.raises(CompositionError):
            compose_cv(composer=Verbose(), **inputs(fit_fixtures_strong))


class PricedFake(FakeComposer):
    """The offline composer, reporting a priced model id.

    ``FakeComposer.model_id`` is ``"fake"``, which ``telemetry.pricing`` treats
    as free because it makes no request. That is correct, and it makes the
    spend gate untestable through the fake: no positive budget can be exceeded
    by a run that costs exactly zero. Overriding only the id prices the same
    offline run, so the gate is exercised with no key, no network and no spend.
    """

    @property
    def model_id(self) -> str:
        return "claude-haiku-4-5"


class UnpricedFake(FakeComposer):
    """The offline composer under a name no price is known for, as ``.env`` may hold."""

    @property
    def model_id(self) -> str:
        return "claude-opus-9"


class TestTheSpendGate:
    def test_a_cv_is_written_with_a_model_that_has_no_price(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """Catches the estimate, which nobody asked for, stopping the CV."""
        result = compose_cv(composer=UnpricedFake(), **inputs(fit_fixtures_strong))

        assert result.rendered.page_count == 1
        assert result.estimate.worst_case_usd is None

    def test_a_spend_limit_it_cannot_check_is_refused(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """Catches a limit passed over because there is no number to compare it with: the one
        run it was set for would go ahead."""
        composer = UnpricedFake()

        with pytest.raises(CompositionError) as refused:
            compose_cv(composer=composer, max_spend=100.0, **inputs(fit_fixtures_strong))

        assert str(refused.value) == (
            "no known price for claude-opus-9, so --max-spend cannot be checked"
        )
        assert composer.positions == 0

    def test_a_run_over_the_budget_is_refused_before_any_position_is_written(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The whole point of the gate: the money is not spent. Catches a
        check placed after the graph runs, which would have paid for every
        position before noticing -- and catches one placed after `select`,
        which would still be free but would report a cost the caller could no
        longer refuse."""
        composer = PricedFake()

        with pytest.raises(CompositionError, match="would cost up to"):
            compose_cv(composer=composer, max_spend=0.0001, **inputs(fit_fixtures_strong))

        assert composer.positions == 0

    def test_the_refusal_names_the_cost_the_calls_and_the_budget(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """A refusal the user cannot act on is a crash with better manners.
        Catches a message that says only "too expensive", leaving them to
        guess what to pass."""
        with pytest.raises(CompositionError) as raised:
            compose_cv(composer=PricedFake(), max_spend=0.0001, **inputs(fit_fixtures_strong))

        message = str(raised.value)

        assert "calls" in message
        assert "--max-spend" in message
        assert "$0.0001" in message

    def test_a_budget_the_run_fits_under_changes_nothing(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """Catches an off-by-one comparison -- `>=` instead of `>` at the
        boundary, or a gate that fires whenever max_spend is passed at all."""
        result = compose_cv(composer=PricedFake(), max_spend=100.0, **inputs(fit_fixtures_strong))

        assert result.rendered.page_count == 1

    def test_no_budget_still_reports_the_estimate(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The number is computed either way. Catches an estimate skipped
        when max_spend is None, which would make the first run's cost
        invisible -- and slice 8's "the second run is free" unprovable."""
        result = compose_cv(composer=FakeComposer(), **inputs(fit_fixtures_strong))

        assert result.estimate.calls == len(result.plan.positions) + 1
        assert result.estimate.worst_case_usd == 0.0

    def test_the_gated_plan_is_the_plan_that_runs(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The reason `select` skips a seeded plan. Catches a pipeline that
        prices one plan and lets the graph build another: the composer would
        be asked for exactly as many positions as the estimate counted, and
        any drift between the two would show up here first."""
        composer = FakeComposer()
        result = compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert composer.positions == len(result.plan.positions)
        assert result.estimate.calls == composer.positions + 1


class TestSummaryRepair:
    def test_only_the_summary_is_written_again(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """Catches a summary nothing checks, and a repair that pays for every
        position again. It also proves code's own opening is not flagged:
        the clean retry still carries it."""
        composer = InventsASpan(bad_rounds=1)

        result = compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert result.repairs == 1
        assert composer.summaries == 2
        assert composer.positions == len(result.plan.positions)
        assert result.summary is not None
        assert "nine years" not in result.summary
        assert result.plan.summary_opening in result.summary

    def test_a_summary_that_keeps_inventing_fails(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """Catches an unbounded retry, or shipping the invented span."""
        with pytest.raises(CompositionError, match="duration"):
            compose_cv(composer=InventsASpan(bad_rounds=99), **inputs(fit_fixtures_strong))
