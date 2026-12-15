"""Evaluators for tests and for running the CLI offline.

``FakeEvaluator`` returns whatever it was given and counts calls, so a test
can prove one request was made rather than ten.

``OverlapEvaluator`` judges by counting words a requirement and a block share.
It exists so the whole pipeline -- ``fit`` and now ``cv`` -- can be exercised
with no key and no cost, and it is explicitly *not* the design: real
sufficiency is the model's call, and word overlap is not sufficiency.

It replaced a score-based fake, which had a bug worth recording. That one
answered STRONG above a cosine of 0.45, a threshold borrowed from real
embeddings -- but the offline path uses the *fake* embedder, whose scores on
the example profile land between 0.011 and 0.082. The threshold was
unreachable, so every requirement came back PARTIAL, every posting scored 50%
coverage, and every offline verdict was SKIP. The gate then refused to
compose a CV for *any* posting, which made the offline ``cv`` path untestable
and made the SKIP demo look like it worked when it was only ever saying the
one thing it could say.

The deeper point is the one Phase 1 already measured and wrote down: deciding
sufficiency from a cosine distance is a coin flip dressed as a threshold --
across two real postings the matching and non-matching ranges were 0.020
apart, a correct match at 0.353 and a nonsensical one at 0.333. Word overlap
is no better as judgment, but it is at least honest about being arithmetic,
and it separates the two example postings cleanly: 9 strong of 11 on the
full-stack posting, 0 strong of 10 on the embedded-firmware one.
"""

from __future__ import annotations

import re

from lazyapply_core.domain import (
    Evidence,
    EvidencePack,
    MatchStatus,
    Profile,
    RequirementEvidence,
)
from lazyapply_core.evaluate.schema import JudgedRequirement, Judgment

STRONG_AT = 2
"""Shared words needed for STRONG. One word is PARTIAL, none is NONE.

Only meaningful for the fake. Real sufficiency is the model's call.
"""

_SPLIT = re.compile(r"[^a-z0-9+.#-]+")

_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "at",
        "for",
        "in",
        "of",
        "or",
        "the",
        "to",
        "with",
        "years",
        "year",
        "experience",
        "strong",
        "solid",
        "proven",
        "ability",
        "able",
        "using",
        "use",
        "used",
        "work",
        "working",
        "across",
        "both",
        "plus",
    ]
)


class FakeEvaluator:
    def __init__(self, result: Judgment, *later: Judgment, error: Exception | None = None) -> None:
        """Answers ``result``, then each of ``later`` in turn, then the last one again.

        A sequence, so a test can stage a rejected answer followed by a good one.
        """
        self._results = (result, *later)
        self._error = error
        self.calls = 0

    def judge(self, pack: EvidencePack, profile: Profile) -> Judgment:
        self.calls += 1
        if self._error:
            raise self._error
        index = min(self.calls, len(self._results)) - 1

        return self._results[index]


class OverlapEvaluator:
    """Judges by shared words. Plumbing only -- see the module docstring."""

    def __init__(self, *, strong_at: int = STRONG_AT) -> None:
        self._strong_at = strong_at
        self.calls = 0

    def judge(self, pack: EvidencePack, profile: Profile) -> Judgment:
        self.calls += 1
        catalogue = pack.unique_evidence()
        return Judgment(matches=[self._judge_one(item, catalogue) for item in pack.items])

    def _judge_one(
        self, item: RequirementEvidence, catalogue: tuple[Evidence, ...]
    ) -> JudgedRequirement:
        """Judge one requirement against every block in the pack.

        Against the whole pack rather than against ``item.hits``, for the same
        reason the real prompt allows it: a block retrieved for one
        requirement can genuinely satisfy another, and the fake embedder's
        per-requirement hits are close to arbitrary anyway -- so scoring only
        those would measure the embedder's noise rather than exercise the
        pipeline.
        """
        wanted = _words(item.requirement.text)
        scored = sorted(
            ((len(wanted & _words(block.composed_text)), block) for block in catalogue),
            key=lambda pair: (-pair[0], pair[1].evidence_id),
        )
        best, block = scored[0] if scored else (0, None)

        if best == 0 or block is None:
            return JudgedRequirement(
                requirement_id=item.requirement.id,
                status=MatchStatus.NONE,
                rationale="No shared wording with any evidence (fake evaluator).",
            )

        status = MatchStatus.STRONG if best >= self._strong_at else MatchStatus.PARTIAL
        return JudgedRequirement(
            requirement_id=item.requirement.id,
            status=status,
            evidence_ids=[block.evidence_id],
            rationale=f"Shares {best} word(s) with the nearest evidence (fake evaluator).",
        )


def _words(text: str) -> frozenset[str]:
    """Content words, lowercased, depluralised, short and common ones dropped.

    Three-letter minimum rather than a longer stoplist: "API" and "AWS"
    matter, "is" and "an" do not, and anything shorter carries no signal at
    this granularity.

    The trailing "s" goes because a posting asks for "React applications"
    while the evidence describes "a React application" -- one shared word
    instead of two, which is the whole difference between PARTIAL and STRONG
    at this threshold. It is not stemming in any real sense, and it is not
    meant to be: the fake's job is to make the offline path exercise the
    pipeline, and this is the smallest change that stops a plural from
    deciding a verdict.
    """
    out: set[str] = set()
    for token in _SPLIT.split(text.lower()):
        if len(token) <= 2 or token in _STOPWORDS:
            continue
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        out.add(token)
    return frozenset(out)
