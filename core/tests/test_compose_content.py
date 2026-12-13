"""Where code takes back what the model was not asked to decide.

Three things the model does not get a say in, each with its own class below:
the rank a bullet inherits, the budget that limits it, and the hard facts on
the heading above it.
"""

import pytest

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.domain import (
    EvidenceKind,
    Link,
    PlanEntry,
    PositionPlan,
    SelectionPlan,
)


def written(*pairs: tuple[str, str]) -> PositionBullets:
    """Bullets as (requirement_id, text), citing one block each."""
    return PositionBullets(
        bullets=[
            ComposedBullet(requirement_id=rid, evidence_ids=[f"ev_test__{rid}"], text=text)
            for rid, text in pairs
        ]
    )


def employer(
    position_id: str = "northwind",
    *,
    period: str = "2022 - present",
    entries: tuple[PlanEntry, ...] = (),
) -> PositionPlan:
    return PositionPlan(
        position_id=position_id,
        label=position_id.title(),
        kind=EvidenceKind.EMPLOYMENT,
        detail="Senior Engineer",
        period=period,
        entries=entries,
    )


def project(
    position_id: str = "lazy-apply", *, entries: tuple[PlanEntry, ...] = ()
) -> PositionPlan:
    return PositionPlan(
        position_id=position_id,
        label="Lazy Apply",
        kind=EvidenceKind.PROJECT,
        detail="",
        period="2026 - present",
        links=(Link(label="Code", url="https://github.com/example/lazy-apply"),),
        entries=entries,
    )


def entry(requirement_id: str, rank: int) -> PlanEntry:
    return PlanEntry(
        requirement_id=requirement_id, evidence_ids=(f"ev_test__{requirement_id}",), rank=rank
    )


def plan_of(*positions: PositionPlan) -> SelectionPlan:
    return SelectionPlan(role_id="r1", profile_version="v1", positions=positions)


class TestRank:
    def test_a_bullet_inherits_the_rank_of_the_requirement_it_answers(self) -> None:
        """The whole reason the model is not asked for a rank. Catches an
        implementation that enumerates the bullets and uses the index --
        which would look right whenever the model happened to answer in plan
        order, and silently reorder the trim loop's victims when it did not."""
        plan = plan_of(employer(entries=(entry("a", 3), entry("b", 0))))
        content = build_content(
            plan, bullets={"northwind": written(("b", "B"), ("a", "A"))}, summary="s"
        )

        ranks = {bullet.text: bullet.rank for bullet in content.all_bullets}
        assert ranks == {"B": 0, "A": 3}

    def test_a_bullet_answering_an_unasked_requirement_is_refused(self) -> None:
        """There is no rank to inherit, so the trim loop could not order it.
        Catches a .get(..., 0) default, which would silently promote invented
        content to the rank that survives trimming longest."""
        plan = plan_of(employer(entries=(entry("a", 1),)))

        with pytest.raises(CompositionError, match="invented"):
            build_content(plan, bullets={"northwind": written(("invented", "X"))}, summary="s")


class TestBudget:
    def test_every_employment_bullet_is_budgeted_as_a_bullet(self) -> None:
        plan = plan_of(employer(entries=(entry("a", 0), entry("b", 1))))
        content = build_content(
            plan, bullets={"northwind": written(("a", "A"), ("b", "B"))}, summary="s"
        )

        assert [b.budget for b in content.experience[0].bullets] == ["bullet", "bullet"]

    def test_a_projects_first_line_is_its_what_and_the_rest_are_how(self) -> None:
        """Amendment B's payoff. Catches a uniform "bullet" assignment, which
        is what the template did before Task 15, and which checks a two-line
        paragraph against a three-line budget."""
        plan = plan_of(project(entries=(entry("a", 0), entry("b", 1), entry("c", 2))))
        content = build_content(
            plan, bullets={"lazy-apply": written(("a", "A"), ("b", "B"), ("c", "C"))}, summary="s"
        )

        assert [b.budget for b in content.projects[0].bullets] == [
            "project_what",
            "project_how",
            "project_how",
        ]

    def test_every_budget_assigned_is_one_the_layout_table_defines(self) -> None:
        """verify.layout raises KeyError on an unknown budget name, which is a
        crash rather than a violation. Catches a typo here, where it is
        cheap, instead of in a render."""
        from lazyapply_core.compose import layout

        plan = plan_of(
            employer(entries=(entry("a", 0),)), project(entries=(entry("b", 0), entry("c", 1)))
        )
        content = build_content(
            plan,
            bullets={
                "northwind": written(("a", "A")),
                "lazy-apply": written(("b", "B"), ("c", "C")),
            },
            summary="s",
        )

        assert all(bullet.budget in layout.BUDGET for bullet in content.all_bullets)


class TestHardFacts:
    def test_the_heading_is_copied_from_the_plan_not_from_the_model(self) -> None:
        """The plan sourced these from profile.json in Task 13. Catches a
        bridge that reads a label off the composer's output."""
        plan = plan_of(employer(entries=(entry("a", 0),)))
        content = build_content(plan, bullets={"northwind": written(("a", "A"))}, summary="s")

        cv_entry = content.experience[0]
        assert (cv_entry.label, cv_entry.period, cv_entry.detail) == (
            "Northwind",
            "2022 - present",
            "Senior Engineer",
        )

    def test_a_projects_links_survive_the_bridge(self) -> None:
        """A project's Code/App URLs exist only in evidence front matter and
        reach the page through PositionPlan.links. Dropping them here is a
        LINK_MISMATCH two steps later, which reads as a renderer bug."""
        plan = plan_of(project(entries=(entry("a", 0),)))
        content = build_content(plan, bullets={"lazy-apply": written(("a", "A"))}, summary="s")

        assert [link.label for link in content.projects[0].links] == ["Code"]

    def test_the_summary_is_passed_through_verbatim(self) -> None:
        plan = plan_of(employer(entries=(entry("a", 0),)))
        content = build_content(
            plan, bullets={"northwind": written(("a", "A"))}, summary="the summary"
        )

        assert content.summary == "the summary"


class TestShape:
    def test_employment_and_projects_land_in_different_sections(self) -> None:
        """Catches a single flat list, which would render a project under
        Experience with an empty job title."""
        plan = plan_of(employer(entries=(entry("a", 0),)), project(entries=(entry("b", 0),)))
        content = build_content(
            plan,
            bullets={"northwind": written(("a", "A")), "lazy-apply": written(("b", "B"))},
            summary="s",
        )

        assert [e.label for e in content.experience] == ["Northwind"]
        assert [e.label for e in content.projects] == ["Lazy Apply"]

    def test_experience_is_ordered_newest_first(self) -> None:
        """The plan groups by whichever requirement matched first, which is
        not an order anyone reads a CV in. Catches passing plan order
        through."""
        plan = plan_of(
            employer("storyball", period="2019 - 2021", entries=(entry("a", 0),)),
            employer("leverate", period="2025 - present", entries=(entry("b", 0),)),
            employer("faintlines", period="2021 - 2023", entries=(entry("c", 0),)),
        )
        content = build_content(
            plan,
            bullets={
                "storyball": written(("a", "A")),
                "leverate": written(("b", "B")),
                "faintlines": written(("c", "C")),
            },
            summary="s",
        )

        assert [e.label for e in content.experience] == ["Leverate", "Faintlines", "Storyball"]

    def test_two_positions_sharing_a_period_keep_plan_order(self) -> None:
        """Two jobs held at once -- which this profile really has. Catches an
        unstable sort, which would swap them between runs and so between
        cache entries."""
        plan = plan_of(
            employer("imagine-spaces", period="2024 - 2025", entries=(entry("a", 0),)),
            employer("byond-xr", period="2024 - 2025", entries=(entry("b", 0),)),
        )
        bullets = {"imagine-spaces": written(("a", "A")), "byond-xr": written(("b", "B"))}

        first = build_content(plan, bullets=bullets, summary="s")
        again = build_content(plan, bullets=bullets, summary="s")

        assert [e.label for e in first.experience] == ["Imagine-Spaces", "Byond-Xr"]
        assert [e.label for e in again.experience] == [e.label for e in first.experience]

    def test_a_position_with_no_bullets_written_is_left_off_the_page(self) -> None:
        """A heading with nothing under it is a formatting bug, not an entry
        -- the same rule trim.py enforces when it drops an entry's last
        bullet. Catches an implementation that emits an entry per plan
        position regardless."""
        plan = plan_of(
            employer(entries=(entry("a", 0),)), employer("storyball", entries=(entry("b", 0),))
        )
        content = build_content(plan, bullets={"northwind": written(("a", "A"))}, summary="s")

        assert [e.label for e in content.experience] == ["Northwind"]

    def test_a_position_written_as_an_empty_list_is_left_off_the_page(self) -> None:
        """Distinct from the case above: the composer answered, with nothing.
        Catches `if written is None` alone."""
        plan = plan_of(employer(entries=(entry("a", 0),)))
        content = build_content(
            plan, bullets={"northwind": PositionBullets(bullets=[])}, summary="s"
        )

        assert content.experience == ()


def test_the_shared_fixture_builds_a_renderable_content(
    content_fixtures: dict[str, object],
) -> None:
    """Exercises conftest's content_fixtures end to end. Catches a fixture
    that drifted from the bridge's signature -- which would fail in slices 7
    and 8 as a dozen unrelated errors at once."""
    content = content_fixtures["content"]
    assert content.summary
    assert content.all_bullets


class TestProvenance:
    def test_a_built_bullet_keeps_the_ids_it_was_written_from(self) -> None:
        """Catches a bridge that copies the prose and drops the citation: the
        stored CV would then have nothing to revise a line from."""
        plan = plan_of(employer(entries=(entry("a", 0),)))
        content = build_content(plan, bullets={"northwind": written(("a", "A"))}, summary="s")

        [bullet] = content.all_bullets
        assert (bullet.requirement_id, bullet.evidence_ids) == ("a", ("ev_test__a",))
