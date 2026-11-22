"""Profile: the hard facts.

These never pass through retrieval and are never paraphrased by a model. They
are injected verbatim into every prompt. Dates, degrees and job titles are
exactly the things an LLM invents most confidently, so they are kept out of the
part of the system that can invent.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, EmailStr, HttpUrl

from lazyapply_core.domain.evidence import EndDate, YearMonth
from lazyapply_core.domain.links import Link


class Education(BaseModel):
    model_config = ConfigDict(frozen=True)

    degree: str
    institution: str
    graduated: YearMonth
    url: HttpUrl | None = None


class Position(BaseModel):
    model_config = ConfigDict(frozen=True)

    company: str
    title: str
    start: YearMonth
    end: EndDate
    url: HttpUrl | None = None


class Profile(BaseModel):
    """Verbatim facts about the candidate. Hand-maintained in profile.json."""

    model_config = ConfigDict(frozen=True)

    name: str
    headline: str
    location: str
    email: EmailStr
    phone: str = ""
    links: tuple[Link, ...] = ()
    education: tuple[Education, ...] = ()
    positions: tuple[Position, ...] = ()
    stack: tuple[str, ...] = ()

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
