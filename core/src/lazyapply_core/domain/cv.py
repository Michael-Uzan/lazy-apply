"""What the renderer is handed.

This is a view-model, not a decision. It carries no Requirement and no
FitReport -- only text, labels and a rank, plus, per bullet, the ids it was
written from, which the renderer ignores and a revision needs. Whoever builds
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

    budget: str = "bullet"
    """Which ``compose.layout.BUDGET`` entry limits this line's height.

    A plain ``str`` rather than an enum of the budget names, because
    ``domain`` imports nothing from its siblings and so cannot see that
    table. ``verify.layout`` raises ``KeyError`` on a name the table does not
    define, which is the guard that matters: a typo would otherwise disable a
    check silently.

    The field exists because the Projects section is budgeted differently
    from Experience -- the design gives a project a *what* line of two lines
    and *how* lines of three. Before it, the template hard-coded
    ``data-budget="bullet"`` everywhere and ``BUDGET["project_what"]`` and
    ``["project_how"]`` had nothing to apply to.

    Never written by a model. ``compose.content`` assigns it from the
    position's kind and the bullet's place in the list.
    """

    requirement_id: str = ""
    evidence_ids: tuple[str, ...] = ()
    """Which requirement this line answers and which blocks it was written from.

    The renderer ignores both. They are here because a stored CV is revised
    line by line, and a line's cited blocks are what the model is shown and
    what the verifiers check it against; the page keeps only prose, so
    without them a revision would have to guess. Empty only on bullets that
    never came from the composer (placeholders in tests and the preview);
    ``CvStore`` treats a stored CV with an empty one as a miss, so no stored
    CV ever reaches a revision without them.
    """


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
    """Job title for employment; a project's tagline, or empty."""

    ai: str = ""
    """A project's AI label, copied from the plan like ``period``."""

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
    more_projects: tuple[CvEntry, ...] = ()
    """Projects named on one line with their links, no bullets. Built by
    ``compose.link_line`` from evidence front matter, never written by a model."""

    @property
    def all_bullets(self) -> tuple[CvBullet, ...]:
        """Every bullet on the page, in document order.

        The trim loop needs one flat ranked list; the renderer needs them
        grouped. Both views come from the same data.
        """
        entries = (*self.experience, *self.projects)
        return tuple(bullet for entry in entries for bullet in entry.bullets)
