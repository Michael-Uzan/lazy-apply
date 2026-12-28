"""Which figures and spans a text states that no source states.

Both lived in ``prose.py`` until polish needed them to check a draft against the owner's own
words. Two copies of "what counts as a number" would drift apart, so both checks read this one.

They do not ask the same question, which is what the flags are for. A CV line is compared with
the cited evidence as written, and its years are dates, which the profile owns. A polished
paragraph is about to *become* evidence: a year in it must be the owner's, and "three teams"
is as much a claim as "3 teams", so there the two spellings mean the same figure. So is a
quantity with no numeral at all, "dozens" or "doubled", which only the same word supports. The
CV's patterns are kept apart from the wider ones, so that widening polish changes no CV.

Nothing is derived or rounded: "from 10 to 20" does not support "doubled". Number words run to
ninety-nine; "half" and "a couple" are not seen, and "thirty thousand" is two words, not 30,000.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_ONES = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
_TEENS = (
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
)
_TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")

_DIGITS = {word: number for number, word in enumerate((*_ONES, *_TEENS), start=1)} | {
    word: number * 10 for number, word in enumerate(_TENS, start=2)
}
"""Each number word's value, so that the two spellings can be compared."""

_UNIT_WORD = "|".join(_ONES)

_COMPOUND = rf"(?:{'|'.join(_TENS)})(?:-(?:{_UNIT_WORD})|\s(?:{_UNIT_WORD})(?!-))?"
"""A ten with its unit, "twenty-five", read as one figure; "twenty one-off" is not one."""

_WORDS = rf"{_COMPOUND}|{'|'.join((*_ONES[1:], *_TEENS))}"
""""one" is left out: in a draft it is mostly a pronoun. Sources read it."""

_QUANTITIES = (
    r"dozens?|hundreds?|thousands?|double(?![\s-]?(?:check|click))|doubled|doubles|doubling"
    r"|triple|tripled|triples|tripling|halve|halved|halves|halving"
)
"""Quantities with no numeral, the same list on both sides. "double-check" counts nothing."""

_SAME_WORD = {
    "dozen": "dozens",
    "hundred": "hundreds",
    "thousand": "thousands",
    **dict.fromkeys(("double", "doubling", "doubles"), "doubled"),
    **dict.fromkeys(("triple", "triples", "tripling"), "tripled"),
    **dict.fromkeys(("halve", "halves", "halving"), "halved"),
}
"""The forms of one quantity word, mapped to a single spelling."""

_NUMERAL = r"\d+(?:[.,]\d+)*"

_NUMBER = re.compile(_NUMERAL)
"""Any numeral, decimals and thousands separators included.

"1.5x" and "1,200" are single figures. An int-only pattern skips the first
entirely -- the exact class of adjustment this check exists for -- and reads
the second as two figures that match nothing.
"""

_NUMBER_OR_WORD = re.compile(rf"{_NUMERAL}|\b(?:{_WORDS}|{_QUANTITIES})\b", re.IGNORECASE)
"""A figure in a polished draft: a numeral, a number word or a quantity word."""

STATED = re.compile(rf"{_NUMERAL}|\b(?:{_WORDS}|one|{_QUANTITIES})\b", re.IGNORECASE)
"""A figure in what the owner said, where "one component" states a 1."""

_YEAR = re.compile(r"^(?:19|20)\d{2}$")
"""A four-digit year is a date, and on a CV dates are the profile's business.

Checking one against the cited evidence's numerals would fail a legitimate
bullet that says when something shipped, while the figure that matters --
the percentage beside it -- is still checked.
"""

_UNITS_OF_TIME = r"[\s-]*(?:years?|yrs?|months?|decades?)\b"

DURATION = re.compile(
    rf"\b(?:\d+\+?|{'|'.join((*_ONES, 'ten'))}|several|many){_UNITS_OF_TIME}", re.IGNORECASE
)
"""Duration phrasing, including the spelled-out forms a digit-only pattern
misses: "over two years" is the same claim as "2+ years".

Deliberately wider than a numeral can reach. "two years" carries none, so the
number check cannot see it, and it is exactly the shape a model reaches for
when it wants to sum up a career. This is the CV's reading.
"""

SPELLED_DURATION = re.compile(
    rf"(?<![\d.])\b(?:\d+(?:\.\d+)*\+?|{_COMPOUND}|one|{_WORDS}|several|many"
    rf"|(?:dozen|hundred|thousand)s?(?:[\s-]+of)?){_UNITS_OF_TIME}",
    re.IGNORECASE,
)
"""Polish's reading: every amount its figures know, decimals included."""

_UNIT = re.compile(r"(?:years?|yrs?|months?|decades?)$")


def unsupported_figures(
    text: str, sources: Iterable[str], *, years: bool, spelled: bool
) -> tuple[str, ...]:
    """The figures in ``text`` no source states, lowercased, in order, repeats kept.

    ``years`` checks four-digit years too. ``spelled`` reads number words as figures, equal to
    their digits, and quantity words as figures of their own.
    """
    pattern, said = (_NUMBER_OR_WORD, STATED) if spelled else (_NUMBER, _NUMBER)
    stated = {figure_value(figure) for source in sources for figure in said.findall(source)}

    return tuple(
        figure.lower()
        for figure in pattern.findall(text)
        if (years or not _YEAR.match(figure)) and figure_value(figure) not in stated
    )


def unsupported_durations(
    text: str, sources: Iterable[str], *, spelled: bool = False
) -> tuple[str, ...]:
    """The spans in ``text`` no source states, as ``text`` wrote them.

    The same span, not the same characters: "a two-year effort" is "over 2 years". A span
    that cannot be read is skipped: ignoring case, a pattern also takes look-alike letters.
    """
    pattern = SPELLED_DURATION if spelled else DURATION
    stated = {_span(match.group(0)) for source in sources for match in pattern.finditer(source)}

    return tuple(
        match.group(0)
        for match in pattern.finditer(text)
        if (span := _span(match.group(0))) is not None and span not in stated
    )


def is_figure(word: str) -> bool:
    """Whether the whole of ``word`` is a figure, spelled or not."""
    return STATED.fullmatch(word) is not None


def figure_value(figure: str) -> str:
    """A figure as compared: digits for a number word, one spelling for a quantity word."""
    word = figure.lower()
    parts = re.split(r"[\s-]+", word)
    if all(part in _DIGITS for part in parts):
        total = sum(_DIGITS[part] for part in parts)

        return str(total)

    return _SAME_WORD.get(word, word)


def _span(phrase: str) -> tuple[str, str] | None:
    """A duration as (amount, unit), whichever way it was spelled.

    A "+" stays on the amount: "12+ years" claims more than "12 years".
    """
    lowered = phrase.lower()
    unit = _UNIT.search(lowered)
    if unit is None:
        return None

    amount = re.sub(r"[\s-]+(?:of)?[\s-]*$", "", lowered[: unit.start()])
    name = unit.group(0).rstrip("s")

    return figure_value(amount), "year" if name == "yr" else name
