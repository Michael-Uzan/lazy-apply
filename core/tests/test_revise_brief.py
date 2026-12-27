"""What a revision call is shown, and the prompts that tell it what to do.

The safety claim of the whole slice is that no user word reaches a model. Part
of it is structural -- ``Revision`` has no free-text field -- and part is here:
the brief holds only stored text, cited blocks and a term from a code-built
list, and the prompts hold no number a constant did not put there.
"""

import re

import pytest

from lazyapply_core.compose.prompts import BULLET_MAX_WORDS, SUMMARY_MAX_WORDS
from lazyapply_core.compose.revise_brief import render_bullet_revision, render_summary_revision
from lazyapply_core.compose.revise_prompts import (
    REVISE_BULLET_SYSTEM,
    REVISE_SUMMARY_SYSTEM,
    SHORTER_SUMMARY_WORDS,
    bullet_system,
    shorter,
)
from lazyapply_core.compose.schema import ComposedBullet
from lazyapply_core.domain import ALLOWED_MOVES, Move, TargetKind
from test_compose_brief import BY_ID, PROFILE, ROLE

CITED = (BY_ID["ev_test__pipeline"], BY_ID["ev_test__dashboard"])


def bullet_brief(term: str | None = None) -> str:
    return render_bullet_revision(
        text="Built the thing.",
        requirement_id="react_production",
        cited=CITED,
        term=term,
        role=ROLE,
    )


class TestBulletBrief:
    def test_it_carries_the_line_the_requirement_and_the_blocks(self) -> None:
        """Catches a brief missing any of the three. Without the line the
        model cannot revise it; without the blocks it has nothing to cite;
        without the requirement it rewrites toward nothing."""
        brief = bullet_brief()

        assert "Built the thing." in brief
        assert "5+ years building production React applications" in brief
        assert "[ev_test__dashboard]" in brief
        assert "[ev_test__pipeline]" in brief

    def test_the_blocks_are_in_id_order_however_they_were_offered(self) -> None:
        """Catches a brief that depends on offer order, which would make the
        same question miss the cache."""
        brief = bullet_brief()

        assert brief.index("ev_test__dashboard") < brief.index("ev_test__pipeline")

    def test_a_term_appears_only_when_one_is_given(self) -> None:
        """Catches an emphasis block on every call, which tells a SHORTER or
        REGENERATE call to push a word nobody chose."""
        assert "<emphasis>" not in bullet_brief()
        assert "<emphasis>\nreact\n</emphasis>" in bullet_brief("react")


class TestSummaryBrief:
    def test_it_carries_the_current_text_and_the_lines(self) -> None:
        """Catches a summary brief that is only the first draft's, which
        leaves the model nothing to revise."""
        lines = (
            ComposedBullet(requirement_id="r", evidence_ids=["ev_test__dashboard"], text="A line."),
        )

        brief = render_summary_revision(
            text="Current words.", bullets=lines, term=None, role=ROLE, profile=PROFILE, opening=""
        )

        assert "<current>\nCurrent words.\n</current>" in brief
        assert "- A line." in brief

    def test_the_opening_code_wrote_is_passed_on(self) -> None:
        """Catches a revision that rewrites the years sentence, which code
        computes from dates and a model must not touch."""
        brief = render_summary_revision(
            text="x",
            bullets=(),
            term=None,
            role=ROLE,
            profile=PROFILE,
            opening="Engineer with experience",
        )

        assert "Engineer with experience" in brief


class TestPrompts:
    def test_there_is_one_per_move_the_menu_allows_and_no_more(self) -> None:
        """Catches the table and the menu drifting. A move on the menu with no
        prompt fails at the button; a prompt for a move off it is dead text."""
        assert set(REVISE_BULLET_SYSTEM) == ALLOWED_MOVES[TargetKind.BULLET] - {Move.DROP}
        assert set(REVISE_SUMMARY_SYSTEM) == ALLOWED_MOVES[TargetKind.SUMMARY]

    def test_there_are_seven_different_prompts(self) -> None:
        """Catches two moves silently sharing a prompt they should not. The
        one sharing that is intended -- REGENERATE and DIFFERENT_EXAMPLE on a
        bullet -- is why eight buttons give seven texts."""
        distinct = {*REVISE_BULLET_SYSTEM.values(), *REVISE_SUMMARY_SYSTEM.values()}

        assert len(distinct) == 7
        assert REVISE_BULLET_SYSTEM[Move.REGENERATE] == REVISE_BULLET_SYSTEM[Move.DIFFERENT_EXAMPLE]

    def test_every_number_in_a_prompt_came_from_a_constant(self) -> None:
        """Catches a hand-typed number in prompt text, which cannot be swept
        against the golden set or tied to the page's budget. Bullet templates
        hold none at all; the summary's are the formatted caps."""
        for template in REVISE_BULLET_SYSTEM.values():
            assert not re.findall(r"\d+", re.sub(r"(?m)^\d+\. ", "", template))

        caps = {str(SUMMARY_MAX_WORDS), str(SHORTER_SUMMARY_WORDS)}
        for prompt in REVISE_SUMMARY_SYSTEM.values():
            assert set(re.findall(r"\d+", re.sub(r"(?m)^\d+\. ", "", prompt))) <= caps

    def test_a_projects_opening_line_gets_a_tighter_cap_than_a_jobs_bullet(self) -> None:
        """Catches one cap for every line. A project's first line is budgeted
        at fewer lines than a bullet, and a revision told the bullet's cap
        would overflow it and fail the layout check."""
        job = bullet_system(Move.REGENERATE, "bullet")
        project = bullet_system(Move.REGENERATE, "project_what")

        assert f"At most {BULLET_MAX_WORDS} words" in job
        assert f"At most {BULLET_MAX_WORDS} words" not in project

    def test_shorter_asks_for_fewer_words_than_a_fresh_line(self) -> None:
        """Catches SHORTER sharing the ordinary cap, which would let a line
        already under it come back unchanged and free no room."""
        cap = BULLET_MAX_WORDS
        assert f"At most {shorter(cap)} words" in bullet_system(Move.SHORTER, "bullet")
        assert shorter(cap) < cap
        assert SHORTER_SUMMARY_WORDS < SUMMARY_MAX_WORDS

    def test_an_unknown_budget_is_an_error(self) -> None:
        """Catches a typo'd budget silently getting some default cap."""
        with pytest.raises(KeyError):
            bullet_system(Move.SHORTER, "nonsense")
