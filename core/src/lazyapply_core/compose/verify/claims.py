"""Which scope claims on a line nothing it answers to has made.

A scope claim says who the work was for, where it ran, or how big it was:
"production", "enterprise customers", "at scale". The posting describes its
own product in exactly those words, and the composer is told to write toward
the posting -- so they drift onto lines whose evidence never said them. A real
CV put "for enterprise customers" and "production" under two employers whose
evidence said neither, and nothing caught it: none of those words is
technology-shaped, so the term check never reads them, and the posting's words
are whitelisted for that check anyway.

A closed list, not "any word from the posting". Lines share words with the
posting all the time, because that is what writing toward a requirement
means; a check over all of them would fire on correct lines and get switched
off. A missing entry costs an uncaught claim; a loose entry costs a check
nobody believes. The first is cheaper, and fixed by adding one line here.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from lazyapply_core.compose.vocab import fold

SCOPE_CLAIMS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(pattern, re.IGNORECASE))
    for name, pattern in (
        ("production", r"\bprod(?:uction)?\b"),
        ("enterprise", r"\benterprises?\b"),
        ("customers", r"\bcustomers?\b"),
        ("at scale", r"\bat scale\b|\blarge[- ]scale\b"),
        ("high traffic", r"\bhigh[- ](?:traffic|volume)\b"),
        ("business-critical", r"\b(?:mission|business)[- ]critical\b"),
        ("worldwide", r"\bworldwide\b"),
        ("millions", r"\b[mb]illions?\b"),
        ("B2B", r"\bb2b\b"),
        ("SaaS", r"\bsaas\b"),
    )
)
"""Each claim's name, for the message, and every way of writing it.

One pattern per claim rather than per word, so "large-scale" in a line is
supported by "at scale" in the evidence: the same claim, said another way.
Whole words only -- "productive" and "products" claim nothing about where
the work ran.

"client" and "global" are left out on purpose. They name code as often as
they name an audience -- client-side rendering, an HTTP client, global
state -- and every one of those would be a false alarm.
"""


def unsupported_claims(text: str, sources: Iterable[str]) -> tuple[str, ...]:
    """The names of the scope claims ``text`` makes that no source makes too."""
    stated = fold(" ".join(sources))
    written = fold(text)

    return tuple(
        name
        for name, pattern in SCOPE_CLAIMS
        if pattern.search(written) and not pattern.search(stated)
    )
