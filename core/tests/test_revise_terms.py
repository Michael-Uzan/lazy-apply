"""Emphasis terms and suggestions: what a user may push, and what code offers.

Both lists come from one function, so a button the interface offers can never
be one the service would then refuse. These tests hold that line from both
sides: a term outside the evidence is never allowed, and a suggestion's term is
always one that is.
"""

from collections.abc import Callable
from typing import Any

import pytest

from lazyapply_core.compose.revise.terms import emphasis_terms, page_terms, suggestions
from lazyapply_core.domain import CvBullet, CvContent, CvEntry, Move, TargetKind

NORTHWIND = "northwind-trading"
GRAPHQL_BLOCK = "ev_northwind__graphql-federation-across-four-services"


def _reworded(content: CvContent, text_for: Callable[[CvBullet], str]) -> CvContent:
    """The same page with every line's prose replaced and the summary emptied
    of names, so what the page *mentions* is exactly what the test says."""

    def entry(item: CvEntry) -> CvEntry:
        lines = tuple(b.model_copy(update={"text": text_for(b)}) for b in item.bullets)
        return item.model_copy(update={"bullets": lines})

    return content.model_copy(
        update={
            "summary": "Engineer.",
            "experience": tuple(entry(e) for e in content.experience),
            "projects": tuple(entry(e) for e in content.projects),
        }
    )


def _terms(fixtures: dict[str, Any], position_id: str = NORTHWIND) -> Any:
    return emphasis_terms(
        position_id,
        content=fixtures["content"],
        evidence=fixtures["by_id"],
        role=fixtures["role"],
    )


class TestPageTerms:
    def test_the_summary_may_push_any_term_some_position_can_back(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a summary list taken from one position, which would hide
        Orchid's Postgres from a summary that is written from every line."""
        fixtures = content_fixtures
        terms = page_terms(fixtures["content"], evidence=fixtures["by_id"], role=fixtures["role"])
        northwind = _terms(fixtures).allowed
        orchid = _terms(fixtures, "orchid-labs").allowed

        assert set(northwind) | set(orchid) <= set(terms.allowed)
        assert not set(terms.allowed) & {g.term for g in terms.greyed}


class TestEmphasisTerms:
    def test_a_tag_of_a_cited_block_is_allowed(self, content_fixtures: dict[str, Any]) -> None:
        """Catches a list built from the role alone, which would offer only
        what the posting says and hide the candidate's other real strengths."""
        allowed = _terms(content_fixtures).allowed

        assert "graphql" in allowed
        assert "react" in allowed

    def test_a_term_only_another_position_has_is_not_allowed(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a vocabulary built over the whole pack, as the term check's
        is. That is right for "did the model invent a technology" and wrong
        here: pushing Python under Northwind would make the line claim
        something the cited blocks never said."""
        terms = _terms(content_fixtures)

        assert "python" not in terms.allowed
        assert "etl" not in terms.allowed

    def test_a_role_term_without_evidence_here_is_greyed_with_a_reason(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a term silently dropped from the list. The user asked for
        it by name in the posting, so the interface owes them the reason it is
        unavailable, naming the employer."""
        terms = _terms(content_fixtures, "orchid-labs")
        greyed = {g.term: g.reason for g in terms.greyed}

        assert "react" not in terms.allowed
        assert "Orchid Labs" in greyed["react"]

    def test_allowed_and_greyed_never_overlap(self, content_fixtures: dict[str, Any]) -> None:
        """Catches one term listed as both a button and an excuse."""
        terms = _terms(content_fixtures, "orchid-labs")

        assert terms.greyed
        assert not set(terms.allowed) & {g.term for g in terms.greyed}

    def test_a_role_word_the_prose_of_a_cited_block_names_is_allowed(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches reading tags only. "Node.js" in the requirement and
        "nodejs" in a tag are one technology; matching raw tokens would grey a
        term the evidence plainly backs."""
        assert "nodejs" in _terms(content_fixtures).allowed

    def test_a_position_not_on_the_page_is_an_error(self, content_fixtures: dict[str, Any]) -> None:
        """Catches an empty answer for a typo. A silent empty list reads as
        "nothing to emphasise here" instead of "that is not a position"."""
        with pytest.raises(ValueError, match="not-a-position"):
            _terms(content_fixtures, "not-a-position")


class TestSuggestions:
    def test_the_longest_line_is_offered_shorter(self, content_fixtures: dict[str, Any]) -> None:
        """Catches a suggestion that does not look at the page. Shortening is
        only worth offering where the room is, so the line that takes the most
        of it is the one named."""
        fixtures = content_fixtures
        base = _reworded(fixtures["content"], lambda bullet: "A line.")
        entry = base.experience[0]
        longer = entry.bullets[1].model_copy(update={"text": "A much longer line " * 10})
        bullets = (entry.bullets[0], longer, *entry.bullets[2:])
        content = base.model_copy(
            update={
                "experience": (entry.model_copy(update={"bullets": bullets}), *base.experience[1:])
            }
        )

        offered = suggestions(content, evidence=fixtures["by_id"], role=fixtures["role"])
        shorter = next(s for s in offered if s.revision.move is Move.SHORTER)

        assert shorter.revision.target.index == 1
        assert shorter.revision.target.position_id == NORTHWIND

    def test_every_suggested_term_is_one_the_term_list_allows(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches the two functions drifting apart: a suggestion button the
        service would refuse is worse than none."""
        fixtures = content_fixtures
        content = _reworded(fixtures["content"], lambda bullet: "Did work.")

        offered = suggestions(content, evidence=fixtures["by_id"], role=fixtures["role"])
        pushes = [s for s in offered if s.revision.move is Move.EMPHASIZE]

        assert pushes
        for push in pushes:
            position_id = push.revision.target.position_id
            assert position_id is not None
            allowed = emphasis_terms(
                position_id, content=content, evidence=fixtures["by_id"], role=fixtures["role"]
            ).allowed
            assert push.revision.term in allowed

    def test_a_term_the_page_never_names_is_offered_in_requirement_order(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches suggestions in alphabetical or dict order. The first
        must-have is the first thing the posting asks for."""
        fixtures = content_fixtures
        content = _reworded(fixtures["content"], lambda bullet: "Did work.")

        offered = suggestions(content, evidence=fixtures["by_id"], role=fixtures["role"])
        first_push = next(s for s in offered if s.revision.move is Move.EMPHASIZE)

        assert first_push.revision.term == "react"

    def test_a_term_already_on_the_page_is_not_offered(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches suggesting what is already there: a check that fires on a
        correct page gets ignored, and then the real ones are ignored too."""
        fixtures = content_fixtures
        content = _reworded(
            fixtures["content"],
            lambda bullet: (
                "Built it in React." if bullet.requirement_id == "react_production" else "Did work."
            ),
        )

        offered = suggestions(content, evidence=fixtures["by_id"], role=fixtures["role"])
        terms = {s.revision.term for s in offered if s.revision.move is Move.EMPHASIZE}

        assert "react" not in terms
        assert "graphql" in terms

    def test_the_suggestion_lands_on_a_line_that_cites_the_term(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches aiming at the position's first line. Pushing GraphQL on a
        line written from the dashboard block would ask the model to work a
        word into a story that never contained it."""
        fixtures = content_fixtures
        content = _reworded(fixtures["content"], lambda bullet: "Did work.")

        offered = suggestions(content, evidence=fixtures["by_id"], role=fixtures["role"])
        push = next(s for s in offered if s.revision.term == "graphql")
        index = push.revision.target.index
        assert index is not None

        assert GRAPHQL_BLOCK in content.experience[0].bullets[index].evidence_ids

    def test_a_line_with_no_provenance_is_never_a_target(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a placeholder bullet, which carries no cited blocks,
        crashing the lookup or becoming a target no move can run on."""
        fixtures = content_fixtures
        stray = CvEntry(
            label="Placeholder",
            period="2020",
            detail="",
            bullets=(CvBullet(text="x " * 500, rank=0),),
        )
        content = fixtures["content"].model_copy(
            update={"experience": (*fixtures["content"].experience, stray)}
        )

        offered = suggestions(content, evidence=fixtures["by_id"], role=fixtures["role"])
        shorter = next(s for s in offered if s.revision.move is Move.SHORTER)

        assert shorter.revision.target.kind is TargetKind.BULLET
        assert shorter.revision.target.position_id in {
            "northwind-trading",
            "orchid-labs",
            "lazy-apply",
        }
