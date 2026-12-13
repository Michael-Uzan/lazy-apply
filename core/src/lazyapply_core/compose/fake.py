"""A composer that writes without a model.

Exists for the same reason ``evaluate.fake`` does: the graph, the verifiers,
the cache and the whole ``cv`` command have to be exercisable with no API
key, no network and no cost. It is explicitly *not* the design -- it writes by
quoting the evidence, which is the one thing a real composer must not do.

Two properties are load-bearing rather than incidental:

- **Deterministic.** Two runs over the same plan produce byte-identical
  bullets, so slice 8's cache tests can prove a second run read the cache
  rather than that the model happened to repeat itself.
- **Grounded.** Every number and every term in a line comes from the block
  the line cites, and duration phrases are stripped. So a content-verification
  failure during an offline run means the verifier is wrong, not that the fake
  tripped it -- which is the only way those tests mean anything.
"""

from __future__ import annotations

import re

from lazyapply_core.compose.base import ProjectDigest
from lazyapply_core.compose.schema import (
    ComposedBullet,
    ComposedSummary,
    PickedTitle,
    PositionBullets,
    ProjectPick,
    RankedProjects,
)
from lazyapply_core.domain import Evidence, PositionPlan, Profile, Role

_MAX_WORDS = 18
"""Long enough to carry a number and a term, short enough to fit a bullet."""

_DURATION = re.compile(r"\b\d+\+?\s*(?:years?|yrs?|months?)\b", re.IGNORECASE)
"""Duration phrasing, stripped rather than quoted.

Slice 7 forbids durations in output outright -- code computes them where one
is needed -- and evidence prose legitimately contains them, so a fake that
quoted blindly would fail its own verifier.
"""


class FakeComposer:
    """Quotes the evidence. Counts its calls."""

    def __init__(self) -> None:
        self.positions = 0
        self.summaries = 0
        self.picks = 0
        self.ranks = 0

    @property
    def model_id(self) -> str:
        """``"fake"`` is in ``telemetry.pricing.FREE_MODELS``, so an offline
        run estimates $0.0000 rather than raising UnknownModelError."""
        return "fake"

    def pick_title(self, role: Role, titles: tuple[str, ...]) -> PickedTitle:
        """The title sharing the most words with the posting's, or none."""
        self.picks += 1
        wanted = _words(role.title)
        shared = [len(wanted & _words(title)) for title in titles]
        best = max(shared, default=0)
        entry = shared.index(best) + 1 if best else None

        return PickedTitle(entry=entry)

    def rank_projects(self, role: Role, candidates: tuple[ProjectDigest, ...]) -> RankedProjects:
        """Alphabetical by id: deterministic, and says nothing about fit."""
        self.ranks += 1
        ordered = sorted(candidates, key=lambda digest: digest.position_id)

        return RankedProjects(
            order=[ProjectPick(position_id=d.position_id, reason="offline") for d in ordered]
        )

    def write_position(
        self,
        position: PositionPlan,
        *,
        evidence: dict[str, Evidence],
        profile: Profile,
        role: Role,
    ) -> PositionBullets:
        self.positions += 1
        return PositionBullets(
            bullets=[
                ComposedBullet(
                    requirement_id=entry.requirement_id,
                    evidence_ids=list(entry.evidence_ids),
                    text=_line(evidence[entry.evidence_ids[0]]),
                )
                for entry in position.entries
            ]
        )

    def write_summary(
        self,
        bullets: tuple[ComposedBullet, ...],
        *,
        role: Role,
        profile: Profile,
        opening: str = "",
    ) -> ComposedSummary:
        self.summaries += 1
        if opening:
            return ComposedSummary(
                text=(
                    f"across {len(bullets)} selected lines. Placeholder summary "
                    f"standing in for tailored prose, written offline."
                )
            )

        return ComposedSummary(
            text=(
                f"{profile.headline}. Placeholder summary standing in for "
                f"tailored prose, written offline from {len(bullets)} selected lines."
            )
        )


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _line(evidence: Evidence) -> str:
    """The opening words of a block's own prose, as a stand-in bullet."""
    without_durations = _DURATION.sub("", evidence.body)
    words = without_durations.split()[:_MAX_WORDS]
    return " ".join(words).rstrip(".,;:") + "."
