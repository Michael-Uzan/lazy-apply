"""A change a user may ask of a finished CV, from a closed menu.

The menu is the safety argument. A revision is a target and a move, and the
pair is checked against ``ALLOWED_MOVES`` when the object is built, so a pair
outside the table cannot exist for a route, a button or a CLI flag to send.
There is no field for free text: ``term`` is the one string, and only one move
takes it, from a list code builds (``compose.revise.terms``).

Considered and left out of v1: a ``job`` target, which bullet moves cover, and
a ``SWAP_PROJECT`` move, which needs a project order the store does not keep.
An enum member nobody can use is dead code that reads like a feature.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TargetKind(StrEnum):
    SUMMARY = "summary"
    BULLET = "bullet"
    PROJECT = "project"


class Move(StrEnum):
    SHORTER = "shorter"
    EMPHASIZE = "emphasize"
    DIFFERENT_EXAMPLE = "different_example"
    REGENERATE = "regenerate"
    DROP = "drop"
    PROMOTE = "promote"
    OMIT = "omit"


ALLOWED_MOVES: dict[TargetKind, frozenset[Move]] = {
    TargetKind.SUMMARY: frozenset({Move.SHORTER, Move.EMPHASIZE, Move.REGENERATE, Move.OMIT}),
    TargetKind.BULLET: frozenset(
        {Move.SHORTER, Move.EMPHASIZE, Move.DIFFERENT_EXAMPLE, Move.REGENERATE, Move.DROP}
    ),
    TargetKind.PROJECT: frozenset({Move.DROP, Move.PROMOTE}),
}
"""Which moves each kind of target accepts. The one place the menu is written.

Whether a project takes ``DROP`` or ``PROMOTE`` depends on where it sits, on the
page or only on the link line, which this table cannot see. ``available_moves``
offers the right one and ``revise_content`` refuses the other."""

TERM_MOVES: frozenset[Move] = frozenset({Move.EMPHASIZE, Move.OMIT})
"""The moves that take a ``term``, and the only ones that may."""


class Target(BaseModel):
    """What a move applies to: the summary, one bullet, or one project."""

    model_config = ConfigDict(frozen=True)

    kind: TargetKind
    position_id: str | None = None
    index: int | None = Field(default=None, ge=0)
    """Place of a bullet within its position, from 0, in document order."""

    @model_validator(mode="after")
    def _names_exactly_what_its_kind_needs(self) -> Target:
        needs_position = self.kind is not TargetKind.SUMMARY
        needs_index = self.kind is TargetKind.BULLET
        if needs_position != (self.position_id is not None):
            raise ValueError(
                f"a {self.kind.value} target {'needs' if needs_position else 'has no'} position"
            )
        if needs_index != (self.index is not None):
            raise ValueError(
                f"a {self.kind.value} target {'needs' if needs_index else 'has no'} index"
            )

        return self

    def spec(self) -> str:
        """The text ``parse`` reads back: what the command line calls this target."""
        if self.kind is TargetKind.BULLET:
            return f"bullet:{self.position_id}:{self.index}"
        if self.kind is TargetKind.PROJECT:
            return f"project:{self.position_id}"

        return "summary"

    @classmethod
    def parse(cls, text: str) -> Target:
        """``summary``, ``bullet:<position>:<index>`` or ``project:<position>``."""
        kind, *rest = text.split(":")
        if kind == TargetKind.BULLET and len(rest) == 2 and rest[1].isdigit():
            return cls(kind=TargetKind.BULLET, position_id=rest[0], index=int(rest[1]))
        if kind == TargetKind.PROJECT and len(rest) == 1:
            return cls(kind=TargetKind.PROJECT, position_id=rest[0])
        if kind == TargetKind.SUMMARY and not rest:
            return cls(kind=TargetKind.SUMMARY)

        raise ValueError(
            f"cannot read target {text!r}: use summary, "
            f"bullet:<position>:<index> or project:<position>"
        )


class Revision(BaseModel):
    """One move on one target."""

    model_config = ConfigDict(frozen=True)

    target: Target
    move: Move
    term: str | None = None
    """The word to push (``EMPHASIZE``) or the phrase to remove (``OMIT``).
    Whether it is allowed is decided against ``compose.revise.terms``, which
    needs the evidence."""

    @model_validator(mode="after")
    def _is_on_the_menu(self) -> Revision:
        if self.move not in ALLOWED_MOVES[self.target.kind]:
            raise ValueError(f"{self.move.value} is not a move for a {self.target.kind.value}")
        if (self.move in TERM_MOVES) != (self.term is not None):
            raise ValueError("emphasize and omit take a term and no other move does")

        return self

    @classmethod
    def parse(cls, target: str, move: str, term: str | None) -> Revision:
        """The command-line form: three strings in, one validated revision out."""
        return cls(target=Target.parse(target), move=Move(move), term=term)
