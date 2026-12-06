"""The three checks that read the prose itself.

| Check | Rule |
|---|---|
| numbers | every numeral in a line appears in a block that line cites |
| terms | every technology-shaped token is in the vocabulary or the cited text |
| durations | every span in a line appears in a block that line cites |

Numbers and durations are both checked against the *cited* blocks rather
than against every block in the pack, so a bullet cannot borrow another
employer's metric or another employer's timeline.

Durations are never *derived*, which is the design's point. Verifying "6
years with React" would mean computing a span from employment dates and
deciding which jobs count as React work -- judgment, in a module that has
none. So a span is allowed only where a cited block already states it, and
code injects any span the page needs. *Do not verify what you can make
impossible.*

The first version of this module forbade spans outright, which read as the
stricter rule and was in fact the weaker one: the example evidence says
"Onboarded four junior engineers over two years", so the offline fixture --
a composer quoting its own evidence verbatim -- failed. A check that fires on
correct content is a check that gets switched off, and the number rule was
right here all along.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.compose.vocab import tokenize
from lazyapply_core.domain import Evidence, Violation, ViolationKind

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
"""Any numeral, decimals and thousands separators included.

"1.5x" and "1,200" are single figures. An int-only pattern skips the first
entirely -- the exact class of adjustment this check exists for -- and reads
the second as two figures that match nothing.
"""

_YEAR = re.compile(r"^(?:19|20)\d{2}$")
"""A four-digit year is a date, and dates are the profile's business.

Checking one against the cited evidence's numerals would fail a legitimate
bullet that says when something shipped, while the figure that matters --
the percentage beside it -- is still checked.
"""

_DURATION = re.compile(
    r"\b(?:\d+\+?|one|two|three|four|five|six|seven|eight|nine|ten|several|many)"
    r"[\s-]*(?:years?|yrs?|months?|decades?)\b",
    re.IGNORECASE,
)
"""Duration phrasing, including the spelled-out forms a digit-only pattern
misses: "over two years" is the same claim as "2+ years".

Deliberately wider than ``_NUMBER`` can reach. "two years" carries no
numeral, so the number check cannot see it, and it is exactly the shape a
model reaches for when it wants to sum up a career.
"""

_TECH_SHAPED = re.compile(r"[A-Z0-9].*[A-Za-z]|.*[0-9+#.].*")
"""Which tokens are even candidates for the term check.

The check needs to know which words in a bullet are technology claims, and
no closed set can answer that -- the vocabulary says what is *allowed*, not
what is a technology. This is the shape filter instead: a token qualifies if
it starts with a capital or a digit, or contains a digit, ``+``, ``#`` or
``.``, which is "GraphQL", "S3", "Node.js", "C++". Plain lowercase English
never qualifies, and sentence-initial capitals are excluded in
``_candidates``, so the check does not fire on every correct bullet and get
switched off.
"""

_EDGES = ".,;:()\"'"
"""Punctuation a word carries in a sentence but not in its name."""


def verify_prose(
    bullets: Mapping[str, PositionBullets],
    *,
    evidence: Mapping[str, Evidence],
    vocabulary: frozenset[str],
) -> tuple[Violation, ...]:
    """Check every written line's numbers, terms and durations.

    Args:
        bullets: what was written, keyed by ``position_id``.
        evidence: every block in the pack, by id. A line's own citations are
            looked up here; an id that is not in the pack is skipped rather
            than raised, because ``verify.content`` runs the citation check
            first and that is where an unknown id is reported.
        vocabulary: the closed set from ``compose.vocab``. Empty disables the
            term check -- see ``_terms``.
    """
    violations: list[Violation] = []
    for position_id, written in bullets.items():
        for bullet in written.bullets:
            cited = tuple(
                evidence[evidence_id]
                for evidence_id in bullet.evidence_ids
                if evidence_id in evidence
            )
            violations.extend(_numbers(bullet, position_id, cited))
            violations.extend(_terms(bullet, position_id, cited, vocabulary))
            violations.extend(_durations(bullet, position_id, cited))
    return tuple(violations)


def _numbers(
    bullet: ComposedBullet, position_id: str, cited: tuple[Evidence, ...]
) -> list[Violation]:
    """Every figure on the line must appear verbatim in a block it cites.

    Compared as written rather than numerically: "60" and "60.0" are the same
    value but not the same claim, and a verifier that parsed them would have
    to decide how much rounding is honest. String equality decides nothing.
    """
    supported = {figure for block in cited for figure in _NUMBER.findall(block.composed_text)}
    return [
        _violation(
            ViolationKind.NUMBER,
            position_id,
            f"{bullet.requirement_id}: the line says {figure!r}, which the evidence "
            f"it cites does not",
        )
        for figure in _NUMBER.findall(bullet.text)
        if not _YEAR.match(figure) and figure not in supported
    ]


def _terms(
    bullet: ComposedBullet,
    position_id: str,
    cited: tuple[Evidence, ...],
    vocabulary: frozenset[str],
) -> list[Violation]:
    """Every technology-shaped token must be one someone has claimed."""
    if not vocabulary:
        # An empty vocabulary disables the check rather than failing every
        # token. A caller that has not built one should get nothing, not a
        # violation per word -- and the citation and coverage tests pass one
        # deliberately, to check their own concern in isolation.
        return []

    allowed = vocabulary | {token for block in cited for token in tokenize(block.composed_text)}
    return [
        _violation(
            ViolationKind.TERM,
            position_id,
            f"{bullet.requirement_id}: the line names {token!r}, which appears in no "
            f"evidence, no tag, the stack or the posting",
        )
        for token in sorted(_candidates(bullet.text))
        if token not in allowed
    ]


def _candidates(text: str) -> frozenset[str]:
    """Tokens in ``text`` shaped like a technology name.

    The first word of each sentence is skipped: "Built" and "Cut" are
    capitalised by grammar, not by being names, and flagging them would make
    the check fire on nearly every bullet. The cost is a real technology that
    opens a sentence, which is a miss rather than a false alarm -- the right
    way round for a check whose value depends on being believed.
    """
    candidates: set[str] = set()
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        for word in sentence.split()[1:]:
            token = word.strip(_EDGES)
            if token and _TECH_SHAPED.fullmatch(token):
                candidates.update(tokenize(token))
    return frozenset(candidates)


def _durations(
    bullet: ComposedBullet, position_id: str, cited: tuple[Evidence, ...]
) -> list[Violation]:
    """Every span on the line must appear in a block it cites.

    Substring rather than token containment, because a span is a phrase: "two
    years" has to match as the pair of words the evidence wrote, not as two
    words that both happen to appear somewhere in the block.

    One violation per line, not per match: the repair is the same either way,
    and a line with two invented spans is not twice as wrong.
    """
    supported = " ".join(block.composed_text.lower() for block in cited)
    for match in _DURATION.finditer(bullet.text):
        if match.group(0).lower() in supported:
            continue
        return [
            _violation(
                ViolationKind.DURATION,
                position_id,
                f"{bullet.requirement_id}: the line claims a duration "
                f"({match.group(0)!r}) that the evidence it cites does not state; "
                f"spans are computed from verified dates, never written",
            )
        ]
    return []


def _violation(kind: ViolationKind, position_id: str, detail: str) -> Violation:
    return Violation(kind=kind, detail=detail, position_id=position_id)
