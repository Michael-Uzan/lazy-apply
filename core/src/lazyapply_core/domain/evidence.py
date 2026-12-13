"""Evidence: one self-contained, citable claim about the user's career.

One ``## block`` in an ``evidence/*.md`` file becomes exactly one Evidence,
which becomes exactly one vector in Qdrant. Chunks are never split mid-story —
that is the entire reason the evidence files are hand-authored.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from lazyapply_core.domain.links import Link

#: Calendar month, e.g. "2023-05". Day-level precision is noise for a CV.
YearMonth = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]

#: An end date is either a month or the open-ended present.
EndDate = YearMonth | Literal["present"]

#: A calendar year, for a project: the month is not known and a CV would not print it.
Year = Annotated[str, StringConstraints(pattern=r"^\d{4}$")]


class AiKind(StrEnum):
    """How much AI a project is, as the author classes it.

    A closed set rather than free text, so a typo fails at ingest and the CV
    can only print one of these four labels. Missing is not ``NONE``: a project
    nobody classified carries no tag, instead of a "No AI" nobody wrote.
    """

    NONE = "none"
    ASSISTED = "ai-assisted"
    LLM = "llm"
    AGENTIC = "agentic"

    @property
    def label(self) -> str:
        """What the CV prints."""
        return _AI_LABELS[self]


_AI_LABELS = {
    AiKind.NONE: "No AI",
    AiKind.ASSISTED: "AI-assisted",
    AiKind.LLM: "LLM app",
    AiKind.AGENTIC: "Agentic AI",
}

#: Floating-point slack on cosine scores. A unit vector dotted with itself
#: computes to 1.0000000000000002 — noise, not an out-of-range score.
_SCORE_TOLERANCE = 1e-9

#: Readable citation anchor, e.g. "ev_leverate__multi-agent-llm-orchestration".
_SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_PREFIX = "ev"
_SEPARATOR = "__"
EvidenceId = Annotated[str, StringConstraints(pattern=rf"^{_PREFIX}_{_SLUG}{_SEPARATOR}{_SLUG}$")]


def make_evidence_id(file_slug: str, title_slug: str) -> str:
    """Build an evidence id from a file name and a block title.

    Lives beside the pattern that validates it, built from the same pieces.
    The format was previously written out in the parser and matched by a regex
    here; two definitions of one format drift apart eventually.
    """
    return f"{_PREFIX}_{file_slug}{_SEPARATOR}{title_slug}"


class EvidenceKind(StrEnum):
    """What a block of evidence belongs to.

    Both kinds are retrieved, matched and cited identically. The distinction
    exists because they render differently on a CV: employment carries a job
    title, a project carries links.
    """

    EMPLOYMENT = "employment"
    PROJECT = "project"


class Evidence(BaseModel):
    """A single retrievable, citable unit of career evidence."""

    model_config = ConfigDict(frozen=True)

    evidence_id: EvidenceId
    """Readable, stable across rewording. Cited verbatim in a FitReport."""

    title: str
    """The ``##`` heading, e.g. "Multi-agent LLM orchestration"."""

    body: str
    """Raw prose, shown to humans. Never the thing that gets embedded."""

    composed_text: str
    """What actually gets embedded: company + title + tags + body.

    Requirement queries are terse ("5+ years React"). Folding the company and
    tags into the embedded text measurably improves matching against them.
    """

    content_hash: str
    """Digest of ``composed_text``. Drives the embedding cache, not identity."""

    company: str | None = None
    role: str | None = None
    start: YearMonth | None = None
    end: EndDate | None = None

    year: Year | None = None
    """A project's year, printed on its heading in place of a date range."""

    tagline: str | None = None
    """A project's few-word description, printed on its heading. Hand-written."""

    ai: AiKind | None = None
    """``None`` means unclassified, which prints nothing."""

    kind: EvidenceKind = EvidenceKind.EMPLOYMENT

    name: str | None = None
    """Project name. ``None`` for employment, where the company is the label."""

    links: tuple[Link, ...] = ()
    """Code / App URLs for a project. Rendered verbatim, never generated."""

    position_id: str = ""
    """Slug of the context, e.g. "northwind" or "lazy-apply".

    Computed by the parser rather than derived here, because slugging lives in
    ``ingest`` and ``domain`` imports nothing from its siblings. It groups
    bullets on the CV and keys the bullet cache, so it must be stable across
    runs for the same reason evidence ids are readable.
    """

    tags: tuple[str, ...] = ()
    source_file: str
    """Relative path of the markdown file this block came from."""

    @property
    def context(self) -> str | None:
        """The label this block appears under: an employer or a project."""
        return self.name if self.kind is EvidenceKind.PROJECT else self.company


class ScoredEvidence(BaseModel):
    """Evidence plus the similarity score that retrieved it."""

    model_config = ConfigDict(frozen=True)

    evidence: Evidence
    score: float = Field(ge=-1.0, le=1.0)
    """Cosine similarity. Recorded for eval tuning, never used directly to
    decide a verdict."""

    @field_validator("score", mode="before")
    @classmethod
    def _clamp_rounding_noise(cls, value: float) -> float:
        """Clamp scores a hair outside [-1, 1]; leave real violations to fail.

        Clamping everything would hide genuine bugs — a score of 5.0 means
        something upstream is broken and should say so.
        """
        if 1.0 < value <= 1.0 + _SCORE_TOLERANCE:
            return 1.0
        if -1.0 - _SCORE_TOLERANCE <= value < -1.0:
            return -1.0
        return value
