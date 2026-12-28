"""The tags of a draft: the owner's tools, then what the model offered and the owner said.

Tags are searched, so one the owner never said would match a posting on an invention. They are
not left to ``check``: code builds them, so nothing has to be refused.

The rule used to be "every word of the tag is a word the owner used", over the CV's tokenizer,
and both halves were wrong. Loose words made "machine learning" out of "learning the machine".
The tokenizer keeps ASCII names only, so ".NET" was found in "the net result", and a tag in
another script was judged by whatever English word sat beside it. Now the whole tag has to
appear as one phrase inside one source, word for word.

Notes are full of comma lists, so the owner's punctuation, a dash or an arrow standing for one,
a double quote, a line break and a "/" each end a phrase: "react, native speakers" is not
"React Native". A name is still read whole ("Node.js", "CI/CD"), either side of a "/" counts
alone, and so does a name with a "'s" after it or backticks or asterisks around it.

Known limit: one ordinary word still passes ("go live" supports "Go").
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from lazyapply_core.compose.vocab import fold

_HYPHEN_CHARACTERS = str.maketrans({"\u2010": "-", "\u2011": "-"})
"""Hyphens that look like "-" and are another character."""

_OPENING = "\"'\u2018\u2019\u201c\u201d([{<,;:!?`*"
"""What a sentence puts before a word. No "." here: ".NET" is not "net"."""

_CLOSING = _OPENING + ")]}>."

_BREAK = re.compile(
    r"""->|[,;:!?()\[\]{}<>"\u201c\u201d\u00ab\u00bb\u2013\u2014\u2192\n\r\u2028\u2029]"""
    r"""|(?<!\S)-+(?!\S)"""
    r"""|\.+(?=\s|["'\u2019\u201d`*]|$)"""
)
"""Where a phrase ends. A "-" only when it stands alone, and a "." only before a space, a
quote or the end, so "Node.js" and ".NET" stay whole."""

_JOINING_HYPHEN = re.compile(r"(?<=\w)-(?=\w)")

_POSSESSIVE = re.compile(r"['\u2019]s$")


def draft_tags(
    offered: Iterable[str], typed: Iterable[str], sources: tuple[str, ...]
) -> tuple[str, ...]:
    """``typed`` as they are, then each of ``offered`` that a source says; no repeats.

    A typed tool the file cannot hold stays, so that the save refuses it by name. An offered
    one is dropped, and so is one holding a comma, which would read back as two. An offered
    tag that is already typed is left to the typed one, so that building from a list built
    before changes nothing: tidied, "(React)." would be added again as "React".
    """
    spoken = [phrase for source in sources for phrase in _phrases(source)]
    own = tuple(typed)
    held = {tag.casefold() for tag in own}
    new = (tag for tag in offered if tag.casefold() not in held)
    supported = (_tidy(tag) for tag in new if _is_said(tag, spoken))
    storable = (tag for tag in supported if "]" not in tag and "," not in tag)
    kept: dict[str, str] = {}
    for tag in (*own, *storable):
        kept.setdefault(tag.casefold(), tag)

    return tuple(kept.values())


def _phrases(source: str) -> list[tuple[str, ...]]:
    """The runs of words a tag may be found in, under each way of reading "-" and "/".

    A hyphen inside a word reads as a space on the owner's side only: "Design-system" says
    "design system".
    """
    text = fold(source).translate(_HYPHEN_CHARACTERS)
    hyphens = (text, _JOINING_HYPHEN.sub(" ", text))
    readings = (reading for each in hyphens for reading in (each, each.replace("/", "\n")))

    return [_words(run) for reading in readings for run in _BREAK.split(reading)]


def _words(text: str) -> tuple[str, ...]:
    """``text`` as words to compare: no accents or capitals, no sentence punctuation."""
    folded = fold(text).casefold().translate(_HYPHEN_CHARACTERS)

    return tuple(_tidy(folded).split())


def _tidy(text: str) -> str:
    """``text`` without the punctuation around each of its words, as it is compared and, for an
    offered tag, stored: "React." and "(React)" are "React"."""
    bare = (word.lstrip(_OPENING).rstrip(_CLOSING) for word in text.split())

    return " ".join(word for word in bare if word)


def _is_said(tag: str, phrases: list[tuple[str, ...]]) -> bool:
    """Whether the whole of ``tag`` is a run of words in one of ``phrases``.

    Only its last word may carry a "'s" there: "the design system's docs" names a design
    system, and "react's native speakers" names no React Native.
    """
    wanted = _words(tag)
    if not any(character.isalnum() for character in tag):
        return False

    size = len(wanted)
    runs = (
        phrase[start : start + size]
        for phrase in phrases
        for start in range(len(phrase) - size + 1)
    )

    return any(
        run[:-1] == wanted[:-1] and wanted[-1] in (run[-1], _POSSESSIVE.sub("", run[-1]))
        for run in runs
    )
