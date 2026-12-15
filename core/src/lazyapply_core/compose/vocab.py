"""The closed set of technologies anyone has claimed.

The union of three sources, as the design specifies: every ``tags:`` entry
across all evidence, ``profile.stack``, and the tokens of the role's own
requirement text. The evidence *prose* is folded in too -- a block that names
Kafka in a sentence without tagging it has still claimed Kafka, and flagging
that would fail a correctly grounded bullet.

Closed is what makes the downstream check free of judgment: a term outside
this union means the model introduced a technology nobody has claimed, which
is exactly the failure worth catching. Nothing here decides whether a word
*is* a technology -- that question lives in ``verify.terms``, where it is a
shape test rather than a lookup.

Accents are folded before anything is split. The split keeps ASCII only, so
"Pokédex" used to become "pok" and "dex", and a real CV was rejected for
writing it beside evidence that said "Pokedex". The evidence was reworded to
match, which hid the bug instead of fixing it.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from lazyapply_core.domain import Evidence, Profile, Role

_SPLIT = re.compile(r"[^a-z0-9+.#-]+")
"""Splits on everything that cannot be part of a technology name.

``+``, ``.``, ``#`` and ``-`` survive, because "C++", "Node.js", "C#" and
"event-driven" are single names. Splitting on them would turn "Node.js" into
"node" and "js" and so stop it matching the stack entry it came from.
"""

_TRIM = ".,;:-"
"""Trailing and leading punctuation a name never carries.

Trimmed rather than split on, which is the whole point: splitting loses the
dot inside "Node.js", trimming only loses the one after "codec.".
"""


def build_vocabulary(
    *,
    evidence: Iterable[Evidence],
    profile: Profile,
    role: Role,
) -> frozenset[str]:
    """Every term a bullet is allowed to name, lowercased.

    Built from the whole pack rather than per position. A term is a claim the
    *candidate* has made; which employer it sits under is the hard facts'
    business, and the per-line grounding is enforced by the number check,
    which does narrow to the blocks each line cites.
    """
    blocks = tuple(evidence)
    sources = [
        *(tag for block in blocks for tag in block.tags),
        *(block.composed_text for block in blocks),
        *profile.stack,
        *(requirement.text for requirement in role.requirements),
    ]
    return frozenset(token for source in sources for token in tokenize(source))


def fold(text: str) -> str:
    """``text`` with its accents removed: "Pokédex" reads as "Pokedex".

    Shared with ``verify.terms``, which splits a line into words before it
    tokenises them and so must fold first, as this module does.
    """
    decomposed = unicodedata.normalize("NFKD", text)

    return "".join(char for char in decomposed if not unicodedata.combining(char))


def tokenize(text: str) -> frozenset[str]:
    """Lowercased tokens, with surrounding punctuation trimmed.

    Shared with ``verify.terms`` so the two sides of the membership test are
    tokenised identically. Two tokenisers would mean a bullet saying "React,"
    failing against a vocabulary holding "react" -- a false violation that
    reads exactly like a real one.
    """
    tokens = (token.strip(_TRIM) for token in _SPLIT.split(fold(text).lower()))
    return frozenset(token for token in tokens if token)
