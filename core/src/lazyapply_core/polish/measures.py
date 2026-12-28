"""Figures written against a unit: percentages, times and sizes.

The figure check compares numbers alone, so beside "200 users" it lets "200 ms" through, and
beside "30 variants" it lets "30%". Here a figure is read together with its unit, as a span is
with "years". Gluing the two into one token was tried first, and refused the owner's own figure
said another way: "200-ms", "5 to 10 ms", "200 milliseconds". So each unit has one name, a
hyphen or a space may stand before it, and a range gives its unit to both ends.

A range is narrow: a dash with no spaces, "to", or "and" after "between". A spaced dash and a
plain "and" were read as ranges once, which lent "%" to the 6 in "from 30 to 6 - 80% less".
"or" is not one, for the same reason.

A number the owner never said at all is left to the figure check, which names it bare.

Every pattern here starts only where a number does. One that could also start inside it was
quadratic: 16,000 digits pasted into a draft took twelve seconds.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator

from lazyapply_core.compose.verify.figures import STATED, figure_value

_UNITS = {
    "%": r"%|\uff05|(?:pct|per[\s-]?cent(?:age[\s-]points?)?)(?!\w)",
    "ms": r"(?:ms|milliseconds?)(?!\w)",
    "s": r"(?:s|secs?|seconds?(?:(?<=-second)|(?<=-seconds)|(?!-(?!long\b)[^\W\d_])))(?!\w)",
    "min": r"(?:mins?|minutes?)(?!\w)",
    "h": r"(?:h|hrs?|hours?)(?!\w)",
    "kb": r"(?:kb|kilobytes?)(?!\w)",
    "mb": r"(?:mb|megabytes?)(?!\w)",
    "gb": r"(?:gb|gigabytes?)(?!\w)",
    "tb": r"(?:tb|terabytes?)(?!\w)",
    "hz": r"hz(?!\w)",
    "khz": r"khz(?!\w)",
    "mhz": r"mhz(?!\w)",
    "ghz": r"ghz(?!\w)",
    "px": r"px(?!\w)",
    "fps": r"fps(?!\w)",
    "rps": r"rps(?!\w)",
    "qps": r"qps(?!\w)",
}
"""Each unit's one name and the ways it is written. Closed, so that "6 k" or "3 x" never
becomes a measure. "two second-tier" is an ordinal; "30-second-long" and "second-long" are not."""

_UNIT_NAMES = tuple((name, re.compile(pattern, re.IGNORECASE)) for name, pattern in _UNITS.items())

_MEASURE = re.compile(
    rf"(?P<between>\bbetween\s)?"
    rf"(?<![\w.,])(?P<first>{STATED.pattern})(?P<first_plus>\+?)"
    rf"(?:(?:[-\u2013]|\sto\s|(?(between)\sand\s|(?!)))"
    rf"(?P<second>{STATED.pattern})(?P<second_plus>\+?))?"
    rf"[\s-]?(?P<unit>{'|'.join(_UNITS.values())})",
    re.IGNORECASE,
)
"""A figure and its unit, or two figures that share one: "5-10 ms", "between 5 and 10 ms".

A "+" stays on its figure, as on a span: "200+ ms" claims more than "200 ms".
"""

_ARTICLE = re.compile(
    r"(?<!\bhalf[\s-])\ban?(?=[\s-](?:(?:millisecond|second|sec|minute|min|hour|hr|month|year|decade)\b))",
    re.IGNORECASE,
)
"""The "a" of "a minute", which in the owner's notes means one, and in "half a minute" not."""


def with_ones(source: str) -> str:
    """``source`` with "a" or "an" before a unit of time read as 1. Never used on a draft."""
    return _ARTICLE.sub("1", source)


def unsupported_measures(draft: str, sources: Iterable[str]) -> tuple[str, ...]:
    """The phrases in ``draft`` that give a figure the owner said a unit they did not."""
    texts = tuple(sources)
    said = {
        (value, unit)
        for text in texts
        for match in _MEASURE.finditer(text)
        for _, value, unit in _figures(match)
    }
    values = {figure_value(figure) for text in texts for figure in STATED.findall(text)}

    # "one" has to be named here: the figure check never reads it in a draft.
    return tuple(
        match.group(0).lower()
        for match in _MEASURE.finditer(draft)
        if any(
            (value, unit) not in said and (value.rstrip("+") in values or figure.lower() == "one")
            for figure, value, unit in _figures(match)
        )
    )


def without_measures(draft: str) -> str:
    """``draft`` with its measures gone, so that "GB" or "200s" is not read as a tool.

    "it" takes their place: the term check skips a sentence's first word, so none may vanish.
    """
    return _MEASURE.sub("it", draft)


def unit_words(sources: Iterable[str]) -> str:
    """The units the sources write, so that "16GB" allows a later "GB"."""
    words = (match.group("unit") for text in sources for match in _MEASURE.finditer(text))

    return " ".join(words)


def _figures(match: re.Match[str]) -> Iterator[tuple[str, str, str]]:
    """Each figure of a measure: as written, as compared, and its unit's one name."""
    unit = next(name for name, pattern in _UNIT_NAMES if pattern.fullmatch(match.group("unit")))
    for name in ("first", "second"):
        figure = match.group(name)
        if figure is not None:
            yield figure, figure_value(figure) + match.group(f"{name}_plus"), unit
