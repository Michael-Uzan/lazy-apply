"""The composing seam.

One protocol, two implementations: a fake that writes offline and a Claude
implementation. The seam exists so that the graph, the verifiers, the cache
and the CLI can all be exercised with no API key -- the same arrangement
``embed.base``, ``store.base``, ``retrieve.base`` and ``evaluate.base``
already use.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from lazyapply_core.compose.schema import (
    ComposedBullet,
    ComposedSummary,
    PickedTitle,
    PositionBullets,
    RankedProjects,
)
from lazyapply_core.domain import Evidence, Move, PositionPlan, Profile, Role


class CompositionError(Exception):
    """Composition failed, or returned something that cannot be placed.

    Covers provider faults -- rate limits, outages, refusals -- and results
    that validate as JSON but have nowhere to go: a bullet answering a
    requirement this position was never asked about has no rank to inherit,
    so the trim loop could not order it.

    Grounding failures are deliberately *not* here. Those are ``Violation``
    values, because the graph repairs them rather than aborting, and raising
    would collapse that distinction -- the same reason ``domain.violation``
    exists at all.
    """


class ProjectDigest(BaseModel):
    """What the ranker is shown of one project: its name and what its blocks are about.

    Block titles and tags only, never the prose. The ranking needs to know what
    a project *is*, and the prose is both the cost and the private part.
    """

    model_config = ConfigDict(frozen=True)

    position_id: str
    name: str
    blocks: tuple[str, ...]
    """One line per evidence block: ``title [tag, tag]``."""


class Composer(Protocol):
    """Writes the prose, and picks which declared title opens it."""

    @property
    def model_id(self) -> str:
        """Which model this composer speaks to, for pricing and for cache keys.

        On the protocol rather than read off the settings by each caller,
        because the two can disagree: ``compose.keys.plan_key`` already folds
        a model id into the key that identifies stored bullets, and a caller
        that priced ``settings.composition_model`` while a composer had been
        constructed with something else would gate the wrong number. The
        offline fake answers ``"fake"``, which ``telemetry.pricing`` treats as
        free because it makes no request.
        """

    def pick_title(self, role: Role, titles: tuple[str, ...]) -> PickedTitle:
        """Choose which of ``titles``, numbered from 1, the posting is for."""

    def rank_projects(self, role: Role, candidates: tuple[ProjectDigest, ...]) -> RankedProjects:
        """Order ``candidates`` by how well each fits the posting, best first."""

    def write_position(
        self,
        position: PositionPlan,
        *,
        evidence: dict[str, Evidence],
        profile: Profile,
        role: Role,
    ) -> PositionBullets:
        """Write every bullet for one employer or project.

        Args:
            position: what to write about, already selected and ranked.
            evidence: every block in the pack, by id. Not only the blocks this
                position cites: a bullet may legitimately be written from a
                block retrieved for a different requirement, exactly as the
                matching step may cite one.
            profile: the verified facts, injected verbatim.
            role: the posting, for the requirement text behind each id.
        """

    def write_summary(
        self,
        bullets: tuple[ComposedBullet, ...],
        *,
        role: Role,
        profile: Profile,
        opening: str = "",
    ) -> ComposedSummary:
        """Write the opening paragraph from the bullets that were kept.

        Runs last on purpose: a summary written before the bullets would
        promise things the page does not go on to show.

        Given an ``opening``, the text returned is only what follows it.
        """

    def revise_bullet(
        self,
        move: Move,
        *,
        text: str,
        requirement_id: str,
        budget: str,
        cited: tuple[Evidence, ...],
        term: str | None,
        role: Role,
    ) -> ComposedBullet:
        """Rewrite one finished bullet as the move asks.

        ``cited`` is what the model may draw on, chosen by code: the blocks
        the line already cites, or for ``DIFFERENT_EXAMPLE`` others from the
        same position. ``term`` is set for ``EMPHASIZE`` and only then, and
        comes from ``compose.revise.terms``. ``budget`` is the line's own
        ``compose.layout`` budget, which sets how long it may be. There is no profile: a bullet is
        written from its blocks alone, as in ``write_position``.
        """

    def revise_summary(
        self,
        move: Move,
        *,
        text: str,
        bullets: tuple[ComposedBullet, ...],
        term: str | None,
        role: Role,
        profile: Profile,
        opening: str = "",
    ) -> ComposedSummary:
        """Rewrite the summary as the move asks.

        ``text`` and the answer are both the part after ``opening``, which
        code wrote and the model never sees changed.
        """
