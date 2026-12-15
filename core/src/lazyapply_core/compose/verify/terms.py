"""Which words on a line name a technology nobody has claimed.

Membership in a closed vocabulary, with two allowances for how English writes
a name. Without them the first real CV was rejected five times running, for
"PDFs", "CVs", "PRs" and "LLM-powered" beside evidence that said PDF, CV, PR
and LLM.

Both allowances are narrow on purpose, so that anything unforeseen is still
rejected. Stripping any trailing "s" would read "Rails" as "rail", and
splitting at any hyphen would read "React-Native" as React.

A count joined to a word -- "21-requirement", "4-team" -- is split at its
hyphen, and the word is held to the shape test on its own. The digit made the
whole thing look like a name, so "21-requirement" was rejected beside
evidence saying "21 requirements". The figure is not lost: the number check
verifies it against the cited blocks.
"""

from __future__ import annotations

import re

from lazyapply_core.compose.vocab import fold, tokenize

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

_SEPARATORS = re.compile(r"[^A-Za-z0-9+.#-]+")
"""``compose.vocab``'s split, case kept: "PRs/CVs" is two names, and the
plural rule needs to see which letters were capitals."""

_ACRONYM_PLURAL = re.compile(r"([A-Z0-9]{2,})s")
"""Capitals then one "s". Only an acronym pluralises this way."""

_COUNTED = re.compile(r"(\d+(?:[.,]\d+)*)-(.+)")
"""A numeral, a hyphen, then a word: "21-requirement", "4-RabbitMQ"."""

_MODIFIER = re.compile(
    r"-(?:assisted|backed|based|built|driven|enabled|facing|generated|powered|side)$"
)
"""English tails that describe a name without being part of it.

A closed list, because the open alternative -- any lowercase tail -- cannot
tell "Kafka-based" from "Vue-router". A missing entry costs a rejected line,
which is visible; a loose pattern costs an invented technology, which is not.
"""


def unclaimed_terms(text: str, allowed: frozenset[str]) -> tuple[str, ...]:
    """The technology-shaped tokens in ``text`` that ``allowed`` does not
    cover, lowercased and sorted."""
    unclaimed = {
        token
        for word in _candidates(text)
        if not _is_claimed(word, allowed)
        for token in tokenize(word)
        if token not in allowed
    }

    return tuple(sorted(unclaimed))


def _is_claimed(word: str, allowed: frozenset[str]) -> bool:
    """Claimed as written, or once its modifier and acronym plural are off."""
    if tokenize(word) <= allowed:
        return True

    name = _MODIFIER.sub("", word)
    plural = _ACRONYM_PLURAL.fullmatch(name)
    singular = plural.group(1) if plural else name

    return tokenize(singular) <= allowed


def _candidates(text: str) -> frozenset[str]:
    """Words in ``text`` shaped like a technology name, case preserved.

    The first word of each sentence is skipped: "Built" and "Cut" are
    capitalised by grammar, not by being names, and flagging them would make
    the check fire on nearly every bullet. The cost is a real technology that
    opens a sentence, which is a miss rather than a false alarm -- the right
    way round for a check whose value depends on being believed.
    """
    candidates: set[str] = set()
    for sentence in re.split(r"(?<=[.!?])\s+", fold(text).strip()):
        for word in sentence.split()[1:]:
            token = _uncounted(word.strip(_EDGES))
            if token and _TECH_SHAPED.fullmatch(token):
                pieces = (piece.strip(_EDGES) for piece in _SEPARATORS.split(token))
                candidates.update(piece for piece in pieces if piece)

    return frozenset(candidates)


def _uncounted(token: str) -> str:
    """``token`` without a leading count: "4-RabbitMQ" is "RabbitMQ"."""
    counted = _COUNTED.fullmatch(token)

    return counted.group(2) if counted else token
