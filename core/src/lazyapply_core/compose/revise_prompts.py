"""Prompt text for revising a finished CV.

One system prompt per move and per kind of text, seven in all, and the user
never writes a word of any of them. A revision is a button: the model is told
what the button means, shown the current text and the blocks it may draw on,
and for ``EMPHASIZE`` one term from a list code built. Free text from a user
would be free instructions to a model, and a model told "make it sound like a
founder" will do it. There is no field that could carry that here.

``REGENERATE`` and ``DIFFERENT_EXAMPLE`` share a bullet prompt, because they
ask the model for the same thing -- a fresh line from the blocks in front of
it. What differs is which blocks code chose to show, and that is code's
decision, not the prompt's.

Numbers come from ``compose.prompts`` and ``compose.layout`` and are formatted
in at import, so the cap in the text and the budget the page enforces cannot
disagree. None is typed inside a string.
"""

from __future__ import annotations

from lazyapply_core.compose.layout import BUDGET, WORDS_PER_LINE
from lazyapply_core.compose.prompts import SUMMARY_MAX_WORDS
from lazyapply_core.domain import Move


def shorter(words: int) -> int:
    """A third under ``words``. "Shorter" with no number is a request a model
    meets by dropping one adjective; the button should free a visible line."""
    return words * 2 // 3


SHORTER_SUMMARY_WORDS = shorter(SUMMARY_MAX_WORDS)

_BULLET_FRAME = """\
You revise one bullet line of a one-page CV. The line was already written and \
checked; you change only what the instruction below asks.

You will be given:
- <role>: the posting being applied to.
- <requirement>: what the line answers, with its id.
- <evidence>: the only accounts of the candidate's work you may draw on, each \
with an id in brackets.
- <line>: the current text, where there is one.

Rules that always hold:

1. Copy the requirement id exactly, and cite the ids of the evidence blocks \
you wrote from. You may not cite a block that is not in <evidence>.

2. Every claim comes from the cited evidence. If the block does not say it, \
it did not happen. Numbers are copied, never adjusted.

3. Name a technology only if the evidence or the requirement names it.

4. Past tense, opening with a verb. No "I", "my" or "we". No adjectives about \
the candidate. At most two sentences. Never write how long anything took or \
lasted.

"""

_BULLET_SHORTER = (
    _BULLET_FRAME
    + """\
Instruction: shorten the line. Keep the claim that answers the requirement \
and every number that goes with it; drop the rest. At most {max_words} words.\
"""
)

_BULLET_EMPHASIZE = (
    _BULLET_FRAME
    + """\
Instruction: rewrite the line so it leads with the term in <emphasis>, \
because that is what the reader should notice first. Use the term only as the \
evidence uses it. Keep every number. At most {max_words} words.\
"""
)

_BULLET_REWRITE = (
    _BULLET_FRAME
    + """\
Instruction: write a new line for this requirement from the evidence given, \
in different words from <line> where there is one. At most {max_words} words.\
"""
)

_SUMMARY_FRAME = """\
You revise the opening paragraph of a one-page CV. It was already written and \
checked; you change only what the instruction below asks.

You will be given the verified facts, the posting, the bullet lines on the \
page, and the current summary in <current>.

Rules that always hold:

1. Use only the facts and the lines given. Every specific -- a technology, a \
number, a domain -- must appear in one of them.

2. No bullet points, no headings. No "I", "my" or "we". No adjectives about \
the candidate. Never write how long anything took or lasted.

3. If an <opening> is given, write only what comes after it.

"""

_SUMMARY_SHORTER = (
    _SUMMARY_FRAME
    + """\
Instruction: shorten the summary, keeping what the lines show most. At most \
{max_words} words.\
"""
)

_SUMMARY_EMPHASIZE = (
    _SUMMARY_FRAME
    + """\
Instruction: rewrite the summary so it gives the term in <emphasis> more \
weight, using it only as the lines use it. At most {max_words} words.\
"""
)

_SUMMARY_REGENERATE = (
    _SUMMARY_FRAME
    + """\
Instruction: write the summary again, in different words from <current>. At \
most {max_words} words.\
"""
)

_SUMMARY_OMIT = (
    _SUMMARY_FRAME
    + """\
Instruction: rewrite the summary without the phrase in <emphasis>. It must not \
appear in any form, and nothing else may take its place as a new claim. Keep \
the rest of what <current> says and keep the sentences readable. At most \
{max_words} words.\
"""
)

REVISE_BULLET_SYSTEM: dict[Move, str] = {
    Move.SHORTER: _BULLET_SHORTER,
    Move.EMPHASIZE: _BULLET_EMPHASIZE,
    Move.REGENERATE: _BULLET_REWRITE,
    Move.DIFFERENT_EXAMPLE: _BULLET_REWRITE,
}
"""The system prompt for each move a bullet accepts, with ``{max_words}`` still
open: the cap is the line's own, so ``bullet_system`` fills it. ``DROP`` is
absent: it asks nothing of a model."""


def bullet_system(move: Move, budget: str) -> str:
    """The prompt for ``move`` on a line with this ``compose.layout`` budget.

    The cap is one line under the budget, as ``compose.prompts`` does for a
    first draft. A project's opening line is budgeted tighter than a job's
    bullet, and a revision told the job's cap would write it too long for the
    page and fail the layout check. ``SHORTER`` asks for a third under.

    Raises:
        KeyError: for a move with no prompt, or a budget the layout does not
            define -- the latter is the guard ``verify.layout`` relies on too.
    """
    cap = (BUDGET[budget] - 1) * WORDS_PER_LINE
    words = shorter(cap) if move is Move.SHORTER else cap

    return REVISE_BULLET_SYSTEM[move].format(max_words=words)


REVISE_SUMMARY_SYSTEM: dict[Move, str] = {
    Move.SHORTER: _SUMMARY_SHORTER.format(max_words=SHORTER_SUMMARY_WORDS),
    Move.EMPHASIZE: _SUMMARY_EMPHASIZE.format(max_words=SUMMARY_MAX_WORDS),
    Move.REGENERATE: _SUMMARY_REGENERATE.format(max_words=SUMMARY_MAX_WORDS),
    Move.OMIT: _SUMMARY_OMIT.format(max_words=SUMMARY_MAX_WORDS),
}
"""The system prompt for each move the summary accepts."""

REVISE_USER = """\
{brief}

Write the revised text.\
"""
