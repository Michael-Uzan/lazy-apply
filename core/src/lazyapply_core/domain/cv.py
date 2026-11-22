"""What the renderer is handed.

This is a view-model, not a decision. It carries no Requirement, no
FitReport and no evidence ids -- only text, labels and a rank. Whoever builds
a CvContent owns the tailoring; the renderer only lays it out.

That separation is what lets the PDF exist before the composer does: slice 2
builds a CvContent from placeholder text and renders a real page.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from lazyapply_core.domain.links import Link


class CvBullet(BaseModel):
    """One line of tailored prose, with its importance."""

    model_config = ConfigDict(frozen=True)

    text: str
    rank: int = Field(ge=0)
    """0 is the most important. The trim loop drops the highest rank first,
    so ranking is how a one-page budget is enforced without asking the model
    to be shorter."""


class CvEntry(BaseModel):
    """One employer or one project, with the bullets written for it."""

    model_config = ConfigDict(frozen=True)

    label: str
    """Employer or project name. Verbatim from profile.json."""

    url: HttpUrl | None = None
    """Hyperlink on the label, where the template asks for one."""

    period: str
    """Pre-formatted, e.g. "2022-present". Formatted by code from the
    profile's dates, never written by a model."""

    detail: str
    """Job title for employment; empty for a project, whose links carry it."""

    links: tuple[Link, ...] = ()
    bullets: tuple[CvBullet, ...] = ()


class CvContent(BaseModel):
    """Everything on the page a model is allowed to write.

    Deliberately narrow. There is no field for a name, an email, a degree or a
    hobbies line, so the template cannot render a generated one -- the renderer
    reads those off ``Profile`` instead. The fields that *are* here and still
    hold hard facts (``CvEntry.label``, ``period``, ``detail``) are copied from
    the profile by ``compose.plan``, and the content verifier checks them back
    against it byte for byte.
    """

    model_config = ConfigDict(frozen=True)

    summary: str
    experience: tuple[CvEntry, ...] = ()
    projects: tuple[CvEntry, ...] = ()

    @property
    def all_bullets(self) -> tuple[CvBullet, ...]:
        """Every bullet on the page, in document order.

        The trim loop needs one flat ranked list; the renderer needs them
        grouped. Both views come from the same data.
        """
        entries = (*self.experience, *self.projects)
        return tuple(bullet for entry in entries for bullet in entry.bullets)
