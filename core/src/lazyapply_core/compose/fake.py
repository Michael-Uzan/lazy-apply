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
from lazyapply_core.domain import Evidence, Move, PositionPlan, Profile, Role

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
        self.revisions = 0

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
        """Quotes the cited blocks again, differently per move.

        ``SHORTER`` keeps the line's first sentence, or half its words if it
        has one. ``EMPHASIZE`` starts from the sentence that names the term.
        The others start from the block's second sentence. Every word is a
        cited block's, so a verifier failure here means the verifier is wrong.
        """
        self.revisions += 1
        if move is Move.SHORTER:
            return _bullet(requirement_id, cited, _shorter(text))

        block, start = cited[0], 0
        if move is Move.EMPHASIZE and term is not None:
            block, start = _naming(term, cited)
        elif move is Move.REGENERATE:
            start = 1 if len(_sentences(cited[0].body)) > 1 else 0

        return _bullet(requirement_id, (block,), _from_sentence(block.body, start))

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
        self.revisions += 1
        if move is Move.SHORTER:
            return ComposedSummary(text=_shorter(text))
        if move is Move.EMPHASIZE and term is not None:
            return ComposedSummary(text=f"{_shorter(text)} Emphasis: {term}.")

        if move is Move.OMIT and term is not None:
            return ComposedSummary(text=_without_phrase(text, term))

        return ComposedSummary(
            text=f"Rewritten offline from {len(bullets)} selected lines for {role.title}."
        )


def _without_phrase(text: str, phrase: str) -> str:
    """``text`` with ``phrase`` cut out, case aside, and the gap closed up."""
    cut = re.sub(re.escape(phrase), "", text, flags=re.IGNORECASE)
    closed = re.sub(r"\s+([.,;:])", r"\1", cut)

    return re.sub(r"\s{2,}", " ", closed).strip()


def _bullet(requirement_id: str, cited: tuple[Evidence, ...], text: str) -> ComposedBullet:
    return ComposedBullet(
        requirement_id=requirement_id,
        evidence_ids=[block.evidence_id for block in cited],
        text=text,
    )


def _sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?])\s+", _DURATION.sub("", text).strip())


def _from_sentence(body: str, start: int) -> str:
    """The block's words from sentence ``start`` on, capped like ``_line``."""
    words = " ".join(_sentences(body)[start:]).split()[:_MAX_WORDS]

    return " ".join(words).rstrip(".,;:") + "."


def _naming(term: str, cited: tuple[Evidence, ...]) -> tuple[Evidence, int]:
    """The block and sentence that name ``term``, else the first block whose
    tags do, else the first block."""
    wanted = term.lower()
    for block in cited:
        for place, sentence in enumerate(_sentences(block.body)):
            if wanted in _words(sentence) or wanted in sentence.lower():
                return block, place

    return next((block for block in cited if wanted in block.tags), cited[0]), 0


def _shorter(text: str) -> str:
    """Strictly fewer words where there are two to choose between."""
    sentences = _sentences(text)
    if len(sentences) > 1:
        return sentences[0]

    words = text.split()

    return " ".join(words[: max(1, len(words) // 2)]).rstrip(".,;:") + "."


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _line(evidence: Evidence) -> str:
    """The opening words of a block's own prose, as a stand-in bullet."""
    without_durations = _DURATION.sub("", evidence.body)
    words = without_durations.split()[:_MAX_WORDS]
    return " ".join(words).rstrip(".,;:") + "."
