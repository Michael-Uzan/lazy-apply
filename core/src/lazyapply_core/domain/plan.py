"""The selection plan: what the composer is asked to write, before it writes.

Produced by pure code from a FitReport and an EvidencePack. Everything the
model needs is decided here -- which evidence serves which requirement, which
position it belongs under, and how important it is -- so the model's only job
is prose.

The plan is also what makes dedup cheap. Two job postings that produce the
same plan produce the same CV by construction, and the plan is computed before
a single token is spent.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from lazyapply_core.domain.evidence import EvidenceId, EvidenceKind
from lazyapply_core.domain.links import Link


class PlanEntry(BaseModel):
    """One requirement, and the evidence chosen to answer it."""

    model_config = ConfigDict(frozen=True)

    requirement_id: str
    evidence_ids: tuple[EvidenceId, ...] = Field(min_length=1)
    """At least one. An entry with no evidence would produce a bullet with
    nothing to cite, which the content verifier would reject anyway."""

    rank: int = Field(ge=0)
    """0 is most important. Derived from the requirement's kind and the
    model's match status in the FitReport:

        must-have + STRONG      0
        must-have + PARTIAL     1
        nice-to-have + STRONG   2
        nice-to-have + PARTIAL  3
        job nothing matched     4  (``compose.history``)
    """


class PositionPlan(BaseModel):
    """One employer or project, and everything to be written about it."""

    model_config = ConfigDict(frozen=True)

    position_id: str
    label: str
    kind: EvidenceKind
    detail: str
    """Job title for employment; a project's tagline, which may be empty."""

    period: str
    ai: str = ""
    """A project's AI label, formatted by code from a fixed set. Empty for
    employment, and for a project nobody classified."""

    url: HttpUrl | None = None
    links: tuple[Link, ...] = ()
    entries: tuple[PlanEntry, ...] = ()


class CutReason(StrEnum):
    """Why an employment position was left off the CV."""

    TOO_MANY = "too_many"
    TOO_OLD = "too_old"


class PositionCut(BaseModel):
    """A job code left off the page, kept so the user can be told."""

    model_config = ConfigDict(frozen=True)

    position_id: str
    label: str
    period: str
    reason: CutReason
    lost_must_haves: tuple[str, ...] = ()
    """Must-have requirement ids whose only evidence on the plan was this job."""


class SelectionPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    role_id: str
    profile_version: str
    positions: tuple[PositionPlan, ...] = ()

    summary_opening: str = ""
    """The words code writes at the start of the summary, empty when it claims
    no years. See ``compose.experience``."""

    project_order: tuple[str, ...] = ()
    """Position ids of the profile's unplanned projects, best fit first.

    In ``plan_key``: the room fill and the link line follow this order, so a
    stored CV must not be reused when it changes."""

    cut: tuple[PositionCut, ...] = ()
    """Jobs removed by ``compose.cutoff``. Shown to the user and deliberately
    absent from ``plan_key``: the key already changes with the positions that
    remain, and a record of what is not on the page identifies nothing."""

    @property
    def entries(self) -> tuple[PlanEntry, ...]:
        """Every entry, in position order."""
        return tuple(entry for position in self.positions for entry in position.entries)
