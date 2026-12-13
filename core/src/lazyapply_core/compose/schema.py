"""What the composing model is asked to return.

Separate from ``domain.cv`` for the same reason ``evaluate.schema`` is
separate from ``domain.fit``: the model supplies only what it can write --
prose, and the ids it wrote the prose from. Rank, budget, employer, dates and
title are assigned by code in ``compose.content``, so there is no field here
for the model to put them in. An absent field is a fact the model cannot
invent, which is a stronger guarantee than an instruction telling it not to.

``evidence_ids`` is a plain ``str`` rather than the domain's
pattern-constrained ``EvidenceId``, so a hallucinated citation fails in the
content verifier with a message naming the id instead of as a schema
violation somewhere less legible. Same choice, same reason, as
``evaluate.schema.JudgedRequirement``.

It has no default, which was a mistake once. A defaulted field is optional in
the JSON schema, and the model took the option: the first real run on the
example data cited nothing for a whole position, twice. An empty list is still
accepted here and rejected by the verifier.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ComposedBullet(BaseModel):
    """One line of a CV, and what it was written from."""

    requirement_id: str = Field(
        description="The requirement id this line answers, copied exactly from the brief."
    )

    evidence_ids: list[str] = Field(
        description=(
            "Ids of the evidence blocks this line was written from, copied "
            "exactly. At least one: a line with nothing behind it is rejected."
        ),
    )

    text: str = Field(
        description=(
            "One CV bullet. Past tense, opening with a verb, no first person, "
            "no claim about how long anything took or lasted, at most two "
            "sentences."
        )
    )


class PositionBullets(BaseModel):
    """Everything written about one employer or project."""

    bullets: list[ComposedBullet] = Field(
        default_factory=list,
        description=(
            "One line per requirement listed for this position, in the same "
            "order. For a project, the first line says what the project is "
            "and the rest say how it was built."
        ),
    )


class PickedTitle(BaseModel):
    """Which of the candidate's titles a posting is for.

    A number from a list rather than a title, so there is no way to answer
    with one the candidate never wrote.
    """

    entry: int | None = Field(
        description="The number of the matching title, or null if none matches."
    )


class ComposedSummary(BaseModel):
    """The CV's opening paragraph."""

    text: str = Field(
        description=(
            "At most four sentences, written only from the bullets already "
            "chosen and the verified facts. No claim about how long anything "
            "took or lasted."
        )
    )


class ProjectPick(BaseModel):
    """One project, placed in the ranking."""

    position_id: str = Field(description="The id of the project, copied exactly from the brief.")
    reason: str = Field(description="One short line: why this project fits this posting.")


class RankedProjects(BaseModel):
    """The offered projects, best fit for the posting first.

    ``position_id`` is a plain ``str`` for the reason ``evidence_ids`` is: an
    id the model made up is rejected by ``compose.rank`` with a message naming
    it, rather than as a schema violation somewhere less legible.
    """

    order: list[ProjectPick] = Field(
        description="Every offered project, best fit first. Each id at most once."
    )
