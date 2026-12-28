"""Which level claims a text makes that no source makes: who the writer was in the work.

The same shape as ``claims.py``, a closed list with one pattern per claim, for the same reason.
It exists for polish: "I built it" turned into "Led the build" is the invention a model reaches
for first, and it is one no number or tool check can see.

"led to" is cause, not rank, on both sides: it neither claims leading nor supports it. Nor does
a "lead time". "manager" is not on the list: a package manager and a state manager are software.

Known limits, so the owner still reads the draft: there is no negation ("I did not lead it"
supports "led"), and it does not ask who led -- "my team lead asked for it" supports "led".
"leading" as an adjective ("leading zeros") is reported like the verb. "directed" is not on the
list, because of the directed graph.

"managed to" and "headed to" are not rank either, while "I own" and "we own" are ownership,
which "its own buttons" is not.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from lazyapply_core.compose.vocab import fold

LEVEL_CLAIMS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(rf"\b(?:{pattern})\b", re.IGNORECASE))
    for name, pattern in (
        ("senior", r"senior|sr"),
        (
            "led",
            r"(?:led|leads?|leading)(?![\s-]+(?:(?:\w+ly[\s-]+)?to|times?)\b)"
            r"|leaders?|leadership|heading[\s-]+up|spearhead(?:s|ed|ing)?"
            r"|headed(?![\s-]+(?:\w+ly[\s-]+)?to\b)",
        ),
        ("managed", r"manag(?:e|es|ed|ing)(?![\s-]+(?:\w+ly[\s-]+)?to\b)"),
        ("head of", r"head[\s-]+of"),
        ("architected", r"architect(?:s|ed|ing)?"),
        ("owned", r"own(?:s|ed|ing|ers?|ership)|(?:(?<=\bi )|(?<=\bwe ))own"),
        ("mentored", r"mentor(?:s|ed|ing|ship)?"),
        ("principal", r"principal"),
        ("supervised", r"supervis(?:e|es|ed|ing|ion|or)|oversaw|oversee(?:s|n|ing)?"),
    )
)
"""Each claim's name, for the message, and the forms that make or support it.

"own" counts only after "I" or "we": "its own buttons" claims no ownership.
"""


def unsupported_levels(text: str, sources: Iterable[str]) -> tuple[str, ...]:
    """The names of the level claims ``text`` makes that no source makes too."""
    stated = tuple(fold(source) for source in sources)
    written = fold(text)

    return tuple(
        name
        for name, pattern in LEVEL_CLAIMS
        if pattern.search(written) and not any(pattern.search(source) for source in stated)
    )
