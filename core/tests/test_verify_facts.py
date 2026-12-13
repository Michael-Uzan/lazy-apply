"""The employer, the dates and the job title, byte for byte.

CvContent has no field for a name, an email or a degree, so the template
cannot render a generated one -- that guarantee is structural. These three
*are* fields, copied from profile.json by convention. This is the check that
makes the convention enforced, and it is the mitigation the design names for
the one hard-fact gap that is not structural.
"""

from typing import Any

from lazyapply_core.compose.verify.facts import verify_facts
from lazyapply_core.domain import Violation, ViolationKind


def run(fixtures: dict[str, Any], content: Any) -> tuple[Violation, ...]:
    return verify_facts(content, plan=fixtures["plan"], profile=fixtures["profile"])


class TestAgainstThePlan:
    def test_the_real_content_verifies_clean(self, content_fixtures: dict[str, Any]) -> None:
        """compose.content copies these off the plan, so the shipped bridge
        must pass. A failure here means the bridge changed, which is exactly
        what this check exists to notice."""
        assert run(content_fixtures, content_fixtures["content"]) == ()

    def test_a_changed_employer_is_a_hard_fact_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches the whole class: anything that lets a model's spelling of
        an employer reach the page."""
        content = content_fixtures["content"]
        tampered = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(update={"label": "Northwind Trading Ltd"}),
                    *content.experience[1:],
                )
            }
        )

        violations = run(content_fixtures, tampered)

        assert [v.kind for v in violations] == [ViolationKind.HARD_FACT]
        assert "Northwind Trading Ltd" in violations[0].detail

    def test_a_changed_period_is_a_hard_fact_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Dates are the thing an LLM invents most confidently. Catches a
        check that compares the label alone."""
        content = content_fixtures["content"]
        tampered = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(update={"period": "2020 - present"}),
                    *content.experience[1:],
                )
            }
        )

        assert any(v.kind is ViolationKind.HARD_FACT for v in run(content_fixtures, tampered))

    def test_a_changed_title_is_a_hard_fact_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """ "Senior Engineer" promoted to "Staff Engineer" is the single most
        damaging line on a CV. Catches a check that skips detail because a
        project's is empty."""
        content = content_fixtures["content"]
        tampered = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(update={"detail": "Staff Engineer"}),
                    *content.experience[1:],
                )
            }
        )

        assert any(v.kind is ViolationKind.HARD_FACT for v in run(content_fixtures, tampered))

    def test_a_changed_ai_label_is_a_hard_fact_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a check that compares period and title but not the AI tag,
        which would let a model turn a "No AI" project into an "Agentic AI" one."""
        content = content_fixtures["content"]
        tampered = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(update={"ai": "Agentic AI"}),
                    *content.experience[1:],
                )
            }
        )

        assert any(v.kind is ViolationKind.HARD_FACT for v in run(content_fixtures, tampered))

    def test_an_entry_with_no_matching_position_is_a_hard_fact_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """An employer the plan never selected. Catches a check that iterates
        the plan and ignores extra content entries -- which is the direction
        an invented job would arrive from."""
        content = content_fixtures["content"]
        invented = content.experience[0].model_copy(
            update={"label": "Acme Corp", "period": "2015 - 2016", "detail": "Engineer"}
        )
        tampered = content.model_copy(update={"experience": (*content.experience, invented)})

        assert any(v.kind is ViolationKind.HARD_FACT for v in run(content_fixtures, tampered))


class TestAgainstTheProfile:
    def test_the_plans_own_employment_facts_are_checked_against_the_profile(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """The chain is content -> plan -> profile. Checking only the first
        link would pass a plan whose own heading drifted -- which is how the
        front-matter bug in Task 13 reached a rendered page.

        The drift is applied to the page *and* the plan together, so the
        first link agrees with itself and only the second can fail. Drifting
        the plan alone would also break the page-to-plan lookup, and the test
        would then pass against a verifier that never reads profile.json at
        all -- which is the verifier it exists to catch.
        """
        plan = content_fixtures["plan"]
        content = content_fixtures["content"]
        drifted_plan = plan.model_copy(
            update={
                "positions": (
                    plan.positions[0].model_copy(update={"label": "northwind trading"}),
                    *plan.positions[1:],
                )
            }
        )
        drifted_content = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(update={"label": "northwind trading"}),
                    *content.experience[1:],
                )
            }
        )

        violations = verify_facts(
            drifted_content,
            plan=drifted_plan,
            profile=content_fixtures["profile"],
        )

        assert [v.kind for v in violations] == [ViolationKind.HARD_FACT]
        assert "profile.json" in violations[0].detail

    def test_a_project_is_not_checked_against_the_profile(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """A project has no Profile.position by design -- its name and dates
        exist only in evidence front matter. Catches a check that looks every
        heading up in the profile and so fails every CV that cites a
        project.

        Matched on ``position_id`` rather than on the label, because the
        profile lookup is keyed by slug and so is what its violation would
        name: a label-only assertion passes against the very check this test
        is written to forbid.
        """
        plan = content_fixtures["plan"]
        content = content_fixtures["content"]
        assert content.projects, "the fixture must contain a project"

        projects = {
            position.position_id
            for position in plan.positions
            if position.label in {entry.label for entry in content.projects}
        }
        assert projects, "the fixture's projects must be in the plan"

        violations = run(content_fixtures, content)

        assert not [v for v in violations if v.position_id in projects]
