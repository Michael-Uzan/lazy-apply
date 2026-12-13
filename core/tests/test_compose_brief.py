"""Laying a position out as prompt text.

The brief is the only thing the composing model sees. Every test here names a
way the layout could mislead it.
"""

from lazyapply_core.compose.brief import render_pick, render_position, render_summary
from lazyapply_core.compose.schema import ComposedBullet
from lazyapply_core.domain import (
    Evidence,
    EvidenceKind,
    Link,
    PlanEntry,
    PositionPlan,
    Profile,
    Requirement,
    RequirementCategory,
    RequirementKind,
    Role,
)


def evidence(slug: str, body: str) -> Evidence:
    return Evidence(
        evidence_id=f"ev_test__{slug}",
        title=slug.replace("-", " ").title(),
        body=body,
        composed_text=f"Northwind - {slug}\n{body}",
        content_hash="0" * 16,
        source_file="test.md",
    )


BY_ID = {
    "ev_test__dashboard": evidence("dashboard", "Rebuilt the dashboard; render time fell 40%."),
    "ev_test__pipeline": evidence("pipeline", "Built an event-driven order pipeline on Kafka."),
    "ev_test__unrelated": evidence("unrelated", "Mentored four engineers through code review."),
}

ROLE = Role(
    role_id="r1",
    title="Senior Full-Stack Engineer",
    company="Meridian Systems",
    raw_text="posting",
    requirements=(
        Requirement(
            id="react_production",
            text="5+ years building production React applications",
            kind=RequirementKind.MUST_HAVE,
            category=RequirementCategory.SKILL,
        ),
        Requirement(
            id="event_driven",
            text="Experience with event-driven architectures",
            kind=RequirementKind.NICE_TO_HAVE,
            category=RequirementCategory.SKILL,
        ),
    ),
)

PROFILE = Profile(
    profile_id="dana-levi",
    name="Dana Levi",
    headline="Senior Full-Stack Engineer",
    location="Tel Aviv, Israel",
    email="dana@example.com",
    stack=("React", "TypeScript", "Python"),
)

EMPLOYER = PositionPlan(
    position_id="northwind",
    label="Northwind Trading",
    kind=EvidenceKind.EMPLOYMENT,
    detail="Senior Engineer",
    period="2022 - present",
    entries=(
        PlanEntry(requirement_id="react_production", evidence_ids=("ev_test__dashboard",), rank=0),
        PlanEntry(requirement_id="event_driven", evidence_ids=("ev_test__pipeline",), rank=2),
    ),
)

PROJECT = PositionPlan(
    position_id="lazy-apply",
    label="Lazy Apply",
    kind=EvidenceKind.PROJECT,
    detail="",
    period="2026 - present",
    links=(Link(label="Code", url="https://github.com/example/lazy-apply"),),
    entries=(
        PlanEntry(requirement_id="react_production", evidence_ids=("ev_test__dashboard",), rank=0),
    ),
)


class TestPositionBrief:
    def test_every_requirement_carries_its_own_text(self) -> None:
        """A bare id tells the model nothing to write toward. Catches a brief
        built from PlanEntry alone, which is all the plan carries."""
        brief = render_position(EMPLOYER, evidence=BY_ID, role=ROLE)

        assert "5+ years building production React applications" in brief
        assert "Experience with event-driven architectures" in brief

    def test_the_evidence_is_quoted_with_its_id(self) -> None:
        """The id is what the bullet must cite. Catches a brief that pastes
        prose without the bracketed id, leaving the model nothing exact to
        copy -- which is what makes the citation check possible at all."""
        brief = render_position(EMPLOYER, evidence=BY_ID, role=ROLE)

        assert "[ev_test__dashboard]" in brief
        assert "render time fell 40%" in brief

    def test_a_block_is_quoted_once_however_many_requirements_cite_it(self) -> None:
        """One block answering two requirements costs its tokens once. The
        same catalogue-then-refer layout evaluate.render uses. Catches a
        per-requirement repeat."""
        shared = EMPLOYER.model_copy(
            update={
                "entries": (
                    PlanEntry(
                        requirement_id="react_production",
                        evidence_ids=("ev_test__dashboard",),
                        rank=0,
                    ),
                    PlanEntry(
                        requirement_id="event_driven",
                        evidence_ids=("ev_test__dashboard",),
                        rank=2,
                    ),
                )
            }
        )

        brief = render_position(shared, evidence=BY_ID, role=ROLE)

        assert brief.count("render time fell 40%") == 1

    def test_blocks_this_position_never_cites_are_left_out(self) -> None:
        """``evidence`` is every block in the pack. Pasting all of them would
        pay for the whole catalogue on every position call, and invite the
        model to cite a block from a different employer under this heading."""
        brief = render_position(EMPLOYER, evidence=BY_ID, role=ROLE)

        assert "Mentored four engineers" not in brief

    def test_the_heading_is_shown_as_context_not_as_something_to_write(self) -> None:
        """The model needs to know whose job it is describing. Catches a brief
        that omits it, which produces bullets with no subject."""
        brief = render_position(EMPLOYER, evidence=BY_ID, role=ROLE)

        assert "Northwind Trading" in brief
        assert "Senior Engineer" in brief

    def test_a_project_brief_asks_for_what_then_how(self) -> None:
        """compose.content budgets a project's first line at two lines and the
        rest at three. The order has to be asked for, or the budgets land on
        the wrong paragraphs. Catches one brief shared by both kinds."""
        brief = render_position(PROJECT, evidence=BY_ID, role=ROLE)

        assert "what" in brief.lower()
        assert "how" in brief.lower()

    def test_an_employment_brief_does_not_ask_for_what_then_how(self) -> None:
        """The counterpart: catches a brief that always asks for it, which
        would make the first bullet of every job a definition of the
        employer."""
        brief = render_position(EMPLOYER, evidence=BY_ID, role=ROLE)

        assert "first line" not in brief.lower()

    def test_the_brief_is_stable_for_the_same_plan(self) -> None:
        """A position_key hit has to mean the model would have been asked the
        same question. Catches set iteration order leaking into the text."""
        assert render_position(EMPLOYER, evidence=BY_ID, role=ROLE) == render_position(
            EMPLOYER, evidence=BY_ID, role=ROLE
        )


class TestSummaryBrief:
    def test_the_summary_brief_carries_the_chosen_bullets(self) -> None:
        """ "The summary call runs last so it can see the bullets that were
        actually chosen." Catches a brief built from the plan instead, which
        would describe content that may since have been trimmed."""
        bullets = (
            ComposedBullet(
                requirement_id="react_production",
                evidence_ids=["ev_test__dashboard"],
                text="Rebuilt the dashboard, cutting render time 40%.",
            ),
        )

        brief = render_summary(bullets, role=ROLE, profile=PROFILE)

        assert "cutting render time 40%" in brief

    def test_the_summary_brief_names_the_role_applied_for(self) -> None:
        brief = render_summary((), role=ROLE, profile=PROFILE)

        assert "Senior Full-Stack Engineer" in brief
        assert "Meridian Systems" in brief

    def test_the_summary_brief_carries_the_verified_facts(self) -> None:
        """The summary may state a fact from the profile without a bullet
        behind it -- a degree, a stack. Catches a brief that shows bullets
        alone, which forces the model to invent or to omit."""
        brief = render_summary((), role=ROLE, profile=PROFILE)

        assert "Dana Levi" in brief

    def test_no_bullets_still_produces_a_coherent_brief(self) -> None:
        """A CV whose every position was cached still needs a summary. Catches
        a dangling empty section the model would feel obliged to fill."""
        brief = render_summary((), role=ROLE, profile=PROFILE)

        assert "<lines>" in brief
        assert brief.strip().endswith("</lines>")


class TestSummaryOpeningBrief:
    OPENING = "Backend Engineer with 8+ years of experience"

    def test_the_brief_shows_the_opening_and_what_is_left_to_write(self) -> None:
        """Catches a model asked for a full-length summary on top of words
        code has already spent."""
        from lazyapply_core.compose.prompts import SUMMARY_MAX_WORDS

        brief = render_summary((), role=ROLE, profile=PROFILE, opening=self.OPENING)

        assert self.OPENING in brief
        assert f"At most {SUMMARY_MAX_WORDS - len(self.OPENING.split())} words" in brief

    def test_without_an_opening_nothing_is_added(self) -> None:
        """Catches an empty block the model would try to fill."""
        brief = render_summary((), role=ROLE, profile=PROFILE)

        assert "<opening>" not in brief


class TestPickBrief:
    def test_the_pick_brief_numbers_the_titles_beside_the_posting(self) -> None:
        """Catches numbering from zero, and a model choosing a title without
        knowing what the posting asks for."""
        brief = render_pick(ROLE, ("Full-Stack & AI Engineer", "QA Engineer"))

        assert "1. Full-Stack & AI Engineer" in brief
        assert "2. QA Engineer" in brief
        assert ROLE.title in brief
        assert all(requirement.text in brief for requirement in ROLE.requirements)


class TestSummaryLength:
    """The one prompt number that a layout constant owns.

    The summary is the only element on the page the trim loop cannot shrink:
    dropping a bullet is a choice between bullets, but there is one summary
    and the CV needs it. So a summary over its line budget is a hard failure
    -- which is how the first real model call ended ("summary uses 6 lines;
    the budget is 5"). Asking for "three or four sentences" says nothing
    about lines.
    """

    def test_the_summary_prompt_states_a_word_cap(self) -> None:
        from lazyapply_core.compose.prompts import SUMMARY_MAX_WORDS, SUMMARY_SYSTEM

        assert str(SUMMARY_MAX_WORDS) in SUMMARY_SYSTEM

    def test_the_cap_is_derived_from_the_target_length(self) -> None:
        """Catches a number typed into the prompt by hand. If the stylesheet's
        wrap width is re-measured, a hand-typed cap keeps asking for the old
        length."""
        from lazyapply_core.compose.layout import WORDS_PER_LINE
        from lazyapply_core.compose.prompts import SUMMARY_MAX_WORDS, SUMMARY_TARGET_LINES

        assert SUMMARY_TARGET_LINES * WORDS_PER_LINE == SUMMARY_MAX_WORDS

    def test_raising_the_limit_does_not_lengthen_the_request(self) -> None:
        """Catches the cap derived from the budget again. The budget is what
        the page accepts; deriving the ask from it would ask for 66 words and
        put the model back at the edge it overshoots."""
        from lazyapply_core.compose.layout import BUDGET
        from lazyapply_core.compose.prompts import SUMMARY_TARGET_LINES

        assert SUMMARY_TARGET_LINES == 4
        assert BUDGET["summary"] == 7


class TestBulletLength:
    """Bullets have line budgets too, and the model cannot see the page.

    Only the summary was given a word cap. The first real runs then produced
    four- and five-line bullets against a budget of three, which the trim loop
    cannot fix: it drops bullets for page count and never rewrites one.
    """

    def test_the_position_prompt_states_the_bullet_cap(self) -> None:
        """Catches a prompt that limits sentences only. Two long sentences
        fill five lines."""
        from lazyapply_core.compose.layout import BUDGET, WORDS_PER_LINE
        from lazyapply_core.compose.prompts import POSITION_SYSTEM

        cap = (BUDGET["bullet"] - 1) * WORDS_PER_LINE

        assert f"At most {cap} words" in POSITION_SYSTEM

    def test_a_projects_two_budgets_are_each_stated(self) -> None:
        """Catches one cap for every line. A project's first line has a
        shorter budget than the rest, so the general cap would overflow it."""
        from lazyapply_core.compose.layout import BUDGET, WORDS_PER_LINE
        from lazyapply_core.compose.prompts import PROJECT_ORDER

        what = (BUDGET["project_what"] - 1) * WORDS_PER_LINE
        how = (BUDGET["project_how"] - 1) * WORDS_PER_LINE

        assert f"at most {what} words" in PROJECT_ORDER
        assert f"at most {how} words" in PROJECT_ORDER
