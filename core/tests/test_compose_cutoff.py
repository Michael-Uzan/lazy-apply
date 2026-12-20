"""Which jobs make the page at all.

A career of thirteen jobs put thirteen headings on the CV and ran it to two
pages, because the quota only ever shrinks a position and never removes one.
"""

from typing import Any

from conftest import NOW
from lazyapply_core.compose.cutoff import apply_cutoff
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.config import CvLimits
from lazyapply_core.domain import (
    CutReason,
    EvidenceKind,
    PositionPlan,
    RequirementKind,
    SelectionPlan,
)


def _cut(fixtures: dict[str, Any], now: str = NOW, **rule: int) -> tuple[SelectionPlan, Any]:
    plan = build_plan(**fixtures)
    result = apply_cutoff(plan, profile=fixtures["profile"], role=fixtures["role"], now=now, **rule)
    return plan, result


def _employers(plan: SelectionPlan) -> list[str]:
    return [p.label for p in plan.positions if p.kind is EvidenceKind.EMPLOYMENT]


def _recent(count: int) -> list[tuple[str, str, str]]:
    """``count`` jobs ending 2021, 2020, ... all well inside fifteen years."""
    return [(f"Firm {i}", f"{2019 - i}-01", f"{2021 - i}-06") for i in range(count)]


class TestByCount:
    def test_more_than_max_positions_drops_the_oldest(self, career: Any) -> None:
        """Catches a count applied to the wrong end, which keeps the oldest
        seven and drops the job the reader most wants to see."""
        _, result = _cut(career(_recent(7)))  # 7 + Northwind + Orchid = 9 jobs

        assert {c.label for c in result.cut} == {"Firm 5", "Firm 6"}
        assert {c.reason for c in result.cut} == {CutReason.TOO_MANY}
        assert len(_employers(result)) == 7
        assert "Firm 0" in _employers(result)

    def test_a_short_recent_career_is_untouched(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """Catches a cutoff that rebuilds or reorders a plan it has nothing to
        cut from, which would change plan_key and strand every stored CV."""
        plan, result = _cut(fit_fixtures_strong)

        assert result == plan
        assert result.cut == ()


class TestByAge:
    def test_a_job_ended_over_the_limit_is_dropped(self, career: Any) -> None:
        """Catches a cutoff that only counts, which keeps a 2011 job on a
        two-job career because there is room."""
        _, result = _cut(career([("Ancient Co", "2005-01", "2011-11")]))

        assert [c.label for c in result.cut] == ["Ancient Co"]
        assert result.cut[0].reason is CutReason.TOO_OLD

    def test_the_boundary_month_is_kept(self, career: Any) -> None:
        """Catches `>=` where `>` belongs, which cuts a job on the very month
        it turns fifteen."""
        _, result = _cut(career([("Edge Co", "2005-01", "2011-12")]))

        assert result.cut == ()

    def test_present_never_ages_out(self, fit_fixtures_weak: dict[str, Any]) -> None:
        """Catches treating "present" as a date, or as no date at all, which
        either cuts the current job or crashes parsing it."""
        _, result = _cut(fit_fixtures_weak, now="2099-01")

        assert "Northwind Trading" in _employers(result)
        assert [c.label for c in result.cut] == ["Orchid Labs"]

    def test_the_newest_is_always_kept(self, career: Any) -> None:
        """Catches an age rule with no floor, which leaves a career that ended
        long ago with an empty Experience section."""
        fixtures = career([("Old One", "1980-01", "1985-01"), ("Old Two", "1986-01", "1988-01")])
        gone = {"northwind-trading", "orchid-labs"}
        fixtures["evidence"] = tuple(e for e in fixtures["evidence"] if e.position_id not in gone)
        fixtures["profile"] = fixtures["profile"].model_copy(
            update={"positions": fixtures["profile"].positions[2:]}
        )

        _, result = _cut(fixtures)

        assert _employers(result) == ["Old Two"]
        assert [c.label for c in result.cut] == ["Old One"]


class TestShape:
    def test_projects_pass_through(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """Catches a cutoff that treats a project as a job, which would drop
        it for having a start date and no employer."""
        plan, result = _cut(fit_fixtures_strong, now="2099-01")

        def projects(p: SelectionPlan) -> list[PositionPlan]:
            return [x for x in p.positions if x.kind is EvidenceKind.PROJECT]

        assert projects(plan)
        assert projects(result) == projects(plan)

    def test_kept_positions_keep_their_order(self, career: Any) -> None:
        """Catches returning the sorted list, which gives two modules an opinion
        about page order -- compose.content owns it."""
        plan, result = _cut(career(_recent(7)))

        kept = [p.position_id for p in result.positions]
        assert kept == [p.position_id for p in plan.positions if p.position_id in kept]

    def test_newest_means_latest_end_not_latest_start(self, career: Any) -> None:
        """Catches ordering by start date, which reads a job begun in 2003 as
        the oldest and cuts it, though it ran until 2024 and outlasts jobs
        that started later."""
        jobs = [
            ("Long Haul", "2003-01", "2024-01"),
            ("Short A", "2020-01", "2021-01"),
            ("Short B", "2019-01", "2020-01"),
        ]
        _, result = _cut(career(jobs), max_positions=4)

        assert [c.label for c in result.cut] == ["Short B"]
        assert "Long Haul" in _employers(result)

    def test_equal_end_dates_order_by_start(self, career: Any) -> None:
        """Catches sorting by dict order or by `period` text, which makes the
        cut, and so plan_key, depend on how the plan happened to be grouped."""
        jobs = [
            ("Twin Early", "2012-01", "2015-06"),
            ("Twin Late", "2014-01", "2015-06"),
            *_recent(4),
        ]
        fixtures = career(jobs)  # 6 added + 2 = 8, one over the limit
        plan = build_plan(**fixtures)
        reversed_plan = plan.model_copy(update={"positions": tuple(reversed(plan.positions))})

        for variant in (plan, reversed_plan):
            result = apply_cutoff(
                variant, profile=fixtures["profile"], role=fixtures["role"], now=NOW
            )
            assert [c.label for c in result.cut] == ["Twin Early"]


class TestNoExceptions:
    def test_a_strong_must_have_match_does_not_save_a_job(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """Catches an exemption for matched jobs, which would let a 20-year-old
        role back onto the page whenever the posting happens to ask for it."""
        plan, result = _cut(fit_fixtures_strong, now="2099-01")

        orchid = next(p for p in plan.positions if p.label == "Orchid Labs")
        assert any(e.rank == 0 for e in orchid.entries)
        assert "Orchid Labs" not in _employers(result)

    def test_a_lost_must_have_is_named(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """Catches a silent cut: a must-have whose only evidence was the cut
        job vanishes from the page with nothing to tell the user."""
        plan, result = _cut(fit_fixtures_strong, now="2099-01")

        kinds = {r.id: r.kind for r in fit_fixtures_strong["role"].requirements}
        orchid = next(p for p in plan.positions if p.label == "Orchid Labs")
        kept_ids = {e.requirement_id for p in result.positions for e in p.entries}
        expected = tuple(
            sorted(
                {
                    e.requirement_id
                    for e in orchid.entries
                    if kinds.get(e.requirement_id) is RequirementKind.MUST_HAVE
                }
                - kept_ids
            )
        )
        assert expected
        assert result.cut[0].lost_must_haves == expected


class TestInThePipeline:
    def test_plan_for_cuts_the_career_it_is_given(self, career: Any) -> None:
        """Catches a plan_for that never calls the cutoff, so the stage exists,
        passes its own tests, and the thirteen-job CV still runs to two pages."""
        from lazyapply_core.compose.pipeline import plan_for

        fixtures = career(_recent(7))
        plan = plan_for(
            report=fixtures["report"],
            role=fixtures["role"],
            profile=fixtures["profile"],
            evidence={e.evidence_id: e for e in fixtures["evidence"]},
            now=NOW,
            limits=CvLimits(),
        )

        assert len(_employers(plan)) == 7
        assert {c.label for c in plan.cut} == {"Firm 5", "Firm 6"}
