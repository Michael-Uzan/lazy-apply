"""Profile: the hard facts.

These never pass through retrieval and are never paraphrased by a model. They
are injected verbatim into every prompt. Dates, degrees and job titles are
exactly the things an LLM invents most confidently, so they are kept out of the
part of the system that can invent.

``location`` is optional because the CV never prints it. It only answers a
relocation or work-permit line in a posting, and many candidates have nothing
useful to put there; a required field invites filler.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    StringConstraints,
)

from lazyapply_core.domain.evidence import EndDate, YearMonth
from lazyapply_core.domain.links import Link
from lazyapply_core.domain.text import NonEmpty

ProfileId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
"""A lowercase slug. It reaches a vector-store filter and a cache path, so
spaces, capitals and underscores are refused at load rather than escaped later."""


MAX_LINKS = 5
"""The most links a profile may hold. Measured with WeasyPrint's layout on the
example profile with a phone and five links labelled LinkedIn, GitHub, Website,
Portfolio and Behance: the contact line stayed one line, 563 of 602 px wide. A
longer set of labels, or a sixth link, may wrap it."""


class Education(BaseModel):
    model_config = ConfigDict(frozen=True)

    degree: NonEmpty
    institution: NonEmpty
    graduated: YearMonth
    url: HttpUrl | None = None
    honours: str = ""


class Position(BaseModel):
    model_config = ConfigDict(frozen=True)

    company: NonEmpty
    title: NonEmpty
    start: YearMonth
    end: EndDate
    url: HttpUrl | None = None


class TargetRole(BaseModel):
    """One kind of job the candidate wants, and their years in that field.

    Declared rather than computed -- see ``compose.experience``.
    """

    model_config = ConfigDict(frozen=True)

    title: NonEmpty
    years: int = Field(ge=0)


class Profile(BaseModel):
    """Verbatim facts about the candidate. Hand-maintained in profile.json."""

    model_config = ConfigDict(frozen=True)

    profile_id: ProfileId
    name: NonEmpty
    headline: NonEmpty
    location: str = ""
    email: EmailStr
    phone: str = ""
    links: tuple[Link, ...] = Field(default=(), max_length=MAX_LINKS)
    education: tuple[Education, ...] = ()
    positions: tuple[Position, ...] = ()
    stack: tuple[NonEmpty, ...] = ()

    looking_for: tuple[TargetRole, ...] = ()
    """Read only to open the CV summary. The fit check never sees it."""

    hobbies: str = ""
    """The Hobbies line, verbatim. Empty means the section is omitted.

    It lives here rather than on ``CvContent`` because the design lists it as
    verbatim from ``profile.json``, and ``CvContent`` is written by a model.
    A ``CvContent.hobbies`` field with no profile source behind it made the
    composer the only thing that could ever fill it -- strictly worse than the
    employer and date fields, which do at least have something to copy and to
    be verified against. Education is kept honest by having no CvContent field
    at all; this is the same guarantee, applied to the same kind of fact.
    """
