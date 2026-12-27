"""The check that an ``OMIT`` rewrite took the phrase out.

``verify_summary`` asks whether a summary *claims* too much. An omit has the
opposite failure: the model hands back the old summary, or one that mentions
the phrase in passing, and nothing the other checks read is wrong. The move
would then report success having done nothing, so this is its own check, and
the one the user can tell failed.

Matching is on whole words after folding case and accents, shared with
``revise.phrases`` so the list that offers a phrase and the check that confirms
it gone cannot disagree about what counts as naming it.
"""

from __future__ import annotations

import re

from lazyapply_core.compose.vocab import fold
from lazyapply_core.domain import Violation, ViolationKind

_SUMMARY_ID = "summary"
_NAME_CHARS = "a-z0-9+#"
"""What a technology name is made of, so "Go" is not found inside "Django"."""


def names_phrase(text: str, phrase: str) -> bool:
    """Whether ``text`` names ``phrase`` as a whole word or words."""
    pattern = rf"(?<![{_NAME_CHARS}]){re.escape(fold(phrase).lower())}(?![{_NAME_CHARS}])"

    return re.search(pattern, fold(text).lower()) is not None


def verify_omitted(text: str, phrase: str) -> tuple[Violation, ...]:
    """A violation if the rewritten summary still names ``phrase``."""
    if not names_phrase(text, phrase):
        return ()

    detail = f"the summary still names {phrase!r}"

    return (Violation(kind=ViolationKind.CLAIM, detail=detail, position_id=_SUMMARY_ID),)
