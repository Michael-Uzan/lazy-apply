"""The closed menu of moves a user may ask of a finished CV.

The table is the whole safety argument for revisions: a pair outside it cannot
be built, so no route, button or CLI flag can ask for one.
"""

import itertools

import pytest
from pydantic import ValidationError

from lazyapply_core.domain import ALLOWED_MOVES, TERM_MOVES, Move, Revision, Target, TargetKind

SUMMARY = Target(kind=TargetKind.SUMMARY)
BULLET = Target(kind=TargetKind.BULLET, position_id="northwind", index=2)
PROJECT = Target(kind=TargetKind.PROJECT, position_id="lazy-apply")
EXAMPLES = {TargetKind.SUMMARY: SUMMARY, TargetKind.BULLET: BULLET, TargetKind.PROJECT: PROJECT}


def _term_for(move: Move) -> str | None:
    return "graphql" if move in TERM_MOVES else None


class TestTheTable:
    def test_the_table_is_the_one_the_owner_approved(self) -> None:
        """Catches a drifted table: this is the menu, written out, so a move
        added by accident shows up as a failing diff and not as a new button."""
        assert {
            TargetKind.SUMMARY: {Move.SHORTER, Move.EMPHASIZE, Move.REGENERATE, Move.OMIT},
            TargetKind.BULLET: {
                Move.SHORTER,
                Move.EMPHASIZE,
                Move.DIFFERENT_EXAMPLE,
                Move.REGENERATE,
                Move.DROP,
            },
            TargetKind.PROJECT: {Move.DROP, Move.PROMOTE},
        } == ALLOWED_MOVES

    @pytest.mark.parametrize(
        ("kind", "move"),
        [(kind, move) for kind, moves in ALLOWED_MOVES.items() for move in sorted(moves, key=str)],
    )
    def test_every_pair_in_the_table_constructs(self, kind: TargetKind, move: Move) -> None:
        revision = Revision(target=EXAMPLES[kind], move=move, term=_term_for(move))

        assert (revision.target.kind, revision.move) == (kind, move)

    @pytest.mark.parametrize(
        ("kind", "move"),
        [
            (kind, move)
            for kind, move in itertools.product(TargetKind, Move)
            if move not in ALLOWED_MOVES[kind]
        ],
    )
    def test_every_pair_outside_the_table_cannot_be_built(
        self, kind: TargetKind, move: Move
    ) -> None:
        """Catches a validator that checks only the pairs someone thought of:
        the whole grid is tried, so a move a target never allowed cannot
        reach a model."""
        with pytest.raises(ValidationError):
            Revision(target=EXAMPLES[kind], move=move, term=_term_for(move))


class TestTerm:
    def test_omit_needs_a_term_and_promote_takes_none(self) -> None:
        """Catches OMIT validated like a plain move: with no phrase it would
        ask a model to remove nothing, and PROMOTE with one would smuggle a
        free string past the closed menu."""
        with pytest.raises(ValidationError):
            Revision(target=SUMMARY, move=Move.OMIT)
        with pytest.raises(ValidationError):
            Revision(target=PROJECT, move=Move.PROMOTE, term="x")

        assert Revision.parse("summary", "omit", "Kubernetes").term == "Kubernetes"

    def test_omit_is_not_a_bullet_move(self) -> None:
        """Catches a menu row added to the wrong kind: OMIT removes a phrase
        from the summary, and a bullet has its own moves for that."""
        with pytest.raises(ValidationError):
            Revision(target=BULLET, move=Move.OMIT, term="x")

    def test_promote_is_a_project_move(self) -> None:
        """Catches PROMOTE missing from the project row, which would leave a
        link-line project with no way onto the page."""
        assert Revision.parse("project:lazy-apply", "promote", None).move is Move.PROMOTE

    def test_emphasize_needs_a_term(self) -> None:
        """Catches an EMPHASIZE with nothing to emphasise, which would hand the
        model the decision of what to push."""
        with pytest.raises(ValidationError, match="term"):
            Revision(target=BULLET, move=Move.EMPHASIZE)

    def test_no_other_move_takes_a_term(self) -> None:
        """Catches a term riding along on SHORTER: it is free text by another
        name, and the prompt for that move has nowhere to put it."""
        with pytest.raises(ValidationError, match="term"):
            Revision(target=BULLET, move=Move.SHORTER, term="graphql")


class TestTarget:
    def test_a_bullet_names_its_position_and_place(self) -> None:
        with pytest.raises(ValidationError):
            Target(kind=TargetKind.BULLET, position_id="northwind")

    def test_a_negative_index_is_refused(self) -> None:
        with pytest.raises(ValidationError):
            Target(kind=TargetKind.BULLET, position_id="northwind", index=-1)

    def test_the_summary_names_nothing_else(self) -> None:
        """Catches a summary target carrying a position, which a caller could
        later read as 'the summary of that job'."""
        with pytest.raises(ValidationError):
            Target(kind=TargetKind.SUMMARY, position_id="northwind")

    def test_a_project_names_no_index(self) -> None:
        with pytest.raises(ValidationError):
            Target(kind=TargetKind.PROJECT, position_id="lazy-apply", index=0)


class TestParse:
    def test_the_command_line_form_round_trips(self) -> None:
        """Catches a parser that accepts what the model refuses, or the reverse:
        the CLI and the API build the same object from text."""
        assert Target.parse("summary") == SUMMARY
        assert Target.parse("bullet:northwind:2") == BULLET
        assert Target.parse("project:lazy-apply") == PROJECT

    @pytest.mark.parametrize("text", ["", "bullet", "bullet:northwind", "bullet:a:x", "job:a"])
    def test_a_malformed_target_is_a_value_error(self, text: str) -> None:
        with pytest.raises(ValueError):
            Target.parse(text)

    def test_a_revision_is_built_from_three_strings(self) -> None:
        revision = Revision.parse("bullet:northwind:2", "emphasize", "graphql")

        assert revision == Revision(target=BULLET, move=Move.EMPHASIZE, term="graphql")

    def test_an_unknown_move_is_a_value_error(self) -> None:
        with pytest.raises(ValueError):
            Revision.parse("summary", "swap_project", None)


class TestSpec:
    @pytest.mark.parametrize(
        "text", ["summary", "bullet:northwind-trading:2", "project:lazy-apply"]
    )
    def test_spec_is_what_parse_reads(self, text: str) -> None:
        """Catches a printed target the command line cannot take back: the
        `moves` table is where a user copies targets from."""
        assert Target.parse(text).spec() == text
