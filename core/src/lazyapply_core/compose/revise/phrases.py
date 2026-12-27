"""The phrases a summary may be asked to drop.

``OMIT`` takes a word from the user, and a free word would be a free
instruction to a model, so the phrase is chosen from a list code builds, as
``EMPHASIZE``'s term is. The list is the evidence tags and the profile's stack
that the summary actually names. It is not ``compose.vocab``'s: that splits
"Google Cloud Platform" into three tokens, and the thing a user wants gone is
the one name.

Only the model's part of the summary is read. The declared opening is code's
words and never rewritten, so a phrase that lives only there would be offered
and then not go.

Its own module because ``terms.py`` is past the size where more logic belongs
in it.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.compose.verify.omitted import names_phrase
from lazyapply_core.domain import CvContent, Evidence, Profile

_JOINT = " .,;:"
"""What sits between the opening and the model's part of a stored summary."""


def model_part(summary: str, opening: str) -> str:
    """The summary without its declared ``opening``: what a model wrote."""
    return summary.removeprefix(opening).lstrip(_JOINT) if opening else summary


def omit_phrases(
    content: CvContent,
    *,
    evidence: Mapping[str, Evidence],
    profile: Profile,
    opening: str,
) -> tuple[str, ...]:
    """What ``OMIT`` may be given on this page's summary, sorted, one per name."""
    text = model_part(content.summary, opening)
    candidates = (*profile.stack, *(tag for block in evidence.values() for tag in block.tags))
    found: dict[str, str] = {}
    for phrase in candidates:
        if names_phrase(text, phrase):
            found.setdefault(phrase.casefold(), phrase)

    return tuple(sorted(found.values(), key=str.casefold))
