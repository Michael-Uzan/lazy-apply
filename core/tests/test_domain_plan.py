"""The selection plan: what the composer will be asked to write about."""

import pytest

from lazyapply_core.domain import EvidenceKind, PlanEntry, PositionPlan, SelectionPlan


def position(position_id: str, *entries: PlanEntry) -> PositionPlan:
    return PositionPlan(
        position_id=position_id,
        label=position_id.title(),
        kind=EvidenceKind.EMPLOYMENT,
        detail="Engineer",
        period="2022 - present",
        entries=entries,
    )


def plan_entry(requirement_id: str, rank: int = 0) -> PlanEntry:
    return PlanEntry(
        requirement_id=requirement_id,
        evidence_ids=("ev_northwind__real-time-trading-dashboard",),
        rank=rank,
    )


class TestPlanEntry:
    def test_requires_at_least_one_evidence_id(self) -> None:
        """A plan entry with no evidence has nothing for the model to work
        from, and would produce an uncitable bullet."""
        with pytest.raises(ValueError):
            PlanEntry(requirement_id="react", evidence_ids=(), rank=0)


class TestSelectionPlan:
    def test_entries_are_flattened_in_position_order(self) -> None:
        plan = SelectionPlan(
            role_id="207aace0a6157aff",
            profile_version="f9bf16560de73b1e",
            positions=(
                position("northwind", plan_entry("react"), plan_entry("websockets", 1)),
                position("orchid", plan_entry("python")),
            ),
        )
        assert [e.requirement_id for e in plan.entries] == ["react", "websockets", "python"]

    def test_an_empty_plan_has_no_entries(self) -> None:
        plan = SelectionPlan(role_id="r", profile_version="p", positions=())
        assert plan.entries == ()
