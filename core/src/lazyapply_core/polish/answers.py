"""An owner's answer to one of the model's questions: does it say anything, and where it goes.

A field's text is the searched paragraph until a draft is accepted, so "not sure." written into
one would be embedded and could be cited. A non-answer is therefore stored nowhere, and only
told to the model so that it stops asking. The list is closed and matched against the whole
answer: a prefix match would throw away "not sure of the count, about 40".
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.stories.templates import TemplateField

_NON_ANSWERS = frozenset(
    {
        "",
        "dont know",
        "i dont know",
        "do not know",
        "i do not know",
        "idk",
        "no idea",
        "i have no idea",
        "no clue",
        "dunno",
        "not sure",
        "im not sure",
        "dont remember",
        "i dont remember",
        "cant remember",
        "i cant remember",
        "cannot remember",
        "i cannot remember",
        "no",
        "nope",
        "nothing",
        "no number",
        "no numbers",
        "none",
        "n/a",
        "n / a",
        "n.a",
        "na",
        "tbd",
        "unknown",
        "skip",
    }
)
"""Written without apostrophes, in lower case and with nothing around them."""

_APOSTROPHES = str.maketrans("", "", "'\u2018\u2019")

_AROUND = ' .,;:!?-\u2013\u2014\u2026"\u201c\u201d\u00ab\u00bb()[]{}<>'
"""Stops, brackets, quotes and dashes: stripped from both ends before matching."""


def is_no_answer(text: str) -> bool:
    """Whether ``text`` is blank, or only says that there is nothing to say."""
    plain = " ".join(text.lower().translate(_APOSTROPHES).split()).strip(_AROUND)

    return plain in _NON_ANSWERS


def merged(answers: Mapping[str, str], field: TemplateField, text: str) -> dict[str, str]:
    """``answers`` with ``text`` added to ``field``: a new line for prose, a comma for tags.

    A copy. What the field already held stays, and no other field changes.
    """
    result = dict(answers)
    added = text.strip()
    if not added:
        return result

    held = result.get(field.key, "").strip()
    separator = "\n"
    if field.use == "tags":
        held = held.rstrip(", ")
        separator = ", "
    result[field.key] = f"{held}{separator}{added}" if held else added

    return result
