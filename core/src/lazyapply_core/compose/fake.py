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

from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets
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

    @property
    def model_id(self) -> str:
        """``"fake"`` is in ``telemetry.pricing.FREE_MODELS``, so an offline
        run estimates $0.0000 rather than raising UnknownModelError."""
        return "fake"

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
    ) -> ComposedSummary:
        self.summaries += 1
        return ComposedSummary(
            text=(
                f"{profile.headline}. Placeholder summary standing in for "
                f"tailored prose, written offline from {len(bullets)} selected lines."
            )
        )


def _line(evidence: Evidence) -> str:
    """The opening words of a block's own prose, as a stand-in bullet."""
    without_durations = _DURATION.sub("", evidence.body)
    words = without_durations.split()[:_MAX_WORDS]
    return " ".join(words).rstrip(".,;:") + "."
