"""What a polished draft says that the owner did not.

An accepted paragraph becomes evidence that CV bullets cite, so an invented number, tool, scope
or level in it would reach a CV with a citation behind it. The prompt asks the model not to;
this is the part that does not take its word. The rules are the CV's own, from
``compose/verify``, held to the owner's title and answers for this one story.

A check that fails correct drafts gets switched off, so form is normalised before anything is
compared: thousands separators, possessives and contractions, "e.g.", hyphen and space
characters. A figure with a unit or a percent sign is read by ``measures``. A level or scope word
is left to its own check, so that "Senior" is not also reported as an unknown tool. For the
same reason a tool is compared by its parts ("Design System" is the owner's "Design-system")
and a source's plural allows the singular. "UI", "PostgreSQL" for "postgres" and "two parts"
still fail: the prompt asks for the owner's own names, and the owner can edit a draft.

Known limits: it reads no negation ("no Kubernetes" supports "Kubernetes"). It only finds what
is added, never what is twisted: two true figures can be swapped. The owner reads the draft
before accepting it. It also misses, or lets through:

- a tool that opens a sentence (``terms`` says why) or is written in lower case ("axe");
- a tool after "etc." or "vs.", which reads as a sentence opener;
- one-letter names and ordinary words ("R", "Go");
- "React-Native" beside "react, a native app", whose parts are each the owner's;
- the unit of a span in days or weeks, which is compared by its figure only.

Some figures pass that should not. "from 30 to 50%" in the notes supports "30%", and "the 90s"
supports "90 seconds". A unit shared by other words is refused: "5 down to 2 ms", "5, 10 and
20 ms", "5 or 10 ms", and "5-10 ms" beside the owner's "5 - 10 ms". The "a" of "an hour" also
supports a bare "1".

And it refuses two figures that are the owner's in other words: "a hundred users" beside "100
users", and "thirty thousand" beside "30,000".
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

from lazyapply_core.compose.verify.claims import SCOPE_CLAIMS, unsupported_claims
from lazyapply_core.compose.verify.figures import (
    SPELLED_DURATION,
    is_figure,
    unsupported_durations,
    unsupported_figures,
)
from lazyapply_core.compose.verify.levels import LEVEL_CLAIMS, unsupported_levels
from lazyapply_core.compose.verify.terms import unclaimed_terms
from lazyapply_core.compose.vocab import tokenize
from lazyapply_core.polish.measures import (
    unit_words,
    unsupported_measures,
    with_ones,
    without_measures,
)
from lazyapply_core.polish.request import PolishRequest

_HYPHEN_CHARACTERS = str.maketrans({"\u2010": "-", "\u2011": "-"})
"""Hyphens that look like "-" and match none of the patterns."""

_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
"""The comma in "1,200", which the owner may well have typed as "1200"."""

_SUFFIX = re.compile(r"(?<=[A-Za-z0-9+#])['\u2019](?:s|m|d|ll|ve|re)\b")
"""A possessive or contraction: the term check reads "I'm" as a tool called "m"."""

_ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e)\.,?", re.IGNORECASE)
"""Their inner dot makes them look like "Node.js" to the term check."""

_HYPHEN = re.compile(r"(?<=[^\W\d_])-(?=[^\W\d_])")
"""A hyphen between two letters. One beside a digit is part of a name or a count."""

_PLURAL_LENGTH = 4
"""The shortest source token read as a plural: "apis", and not "aws"."""

_HEAD = re.compile(r"\bhead(?=[\s-]+of\b)", re.IGNORECASE)
"""The "Head" of "Head of", which the level check judges as two words and no token matches."""

_BARE_FIGURE = re.compile(r"\d+(?:\.\d+)*(?:st|nd|rd|th)?")
"""A token the figure check already judges. "6k" and "30+" are not: they say more than "6"."""

_LEADING_FIGURE = re.compile(r"\d+(?:\.\d+)*")


class Failure(BaseModel):
    """One thing the draft says that the owner did not, as the screen names it."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["number", "tool", "scope", "level"]
    text: str


def check_draft(paragraph: str, request: PolishRequest) -> tuple[Failure, ...]:
    """Every unsupported figure, tool, scope and level in ``paragraph``, each once.

    Sources are the title and answers. The job title supports level claims only: it says who
    the owner was, not what this story did.
    """
    draft = _plain(paragraph)
    sources = tuple(_plain(source) for source in request.sources())
    timed = tuple(with_ones(source) for source in sources)
    spans = unsupported_durations(draft, timed, spelled=True)
    # "it" and not a blank: the term check skips a sentence's first word, so none may vanish.
    timeless = SPELLED_DURATION.sub(
        lambda match: "it" if match.group(0) in spans else match.group(0), draft
    )
    measures = unsupported_measures(timeless, timed)
    figures = unsupported_figures(timeless, timed, years=True, spelled=True)
    titles = (_plain(request.job_title),) if request.job_title else ()

    named = _HEAD.sub("it", without_measures(timeless))

    failures = (
        *(Failure(kind="number", text=text) for text in (*spans, *measures, *figures)),
        *(Failure(kind="tool", text=text) for text in _tools(named, sources, figures)),
        *(Failure(kind="scope", text=text) for text in unsupported_claims(draft, sources)),
        *(
            Failure(kind="level", text=text)
            for text in unsupported_levels(draft, (*sources, *titles))
        ),
    )

    return tuple(dict.fromkeys(failures))


def _plain(text: str) -> str:
    """``text`` with the differences of form removed, for both sides alike."""
    spaced = " ".join(text.translate(_HYPHEN_CHARACTERS).split())
    joined = _THOUSANDS.sub("", spaced)
    whole = _SUFFIX.sub("", joined)

    return _ABBREVIATION.sub("so", whole)


def _tools(draft: str, sources: tuple[str, ...], figures: tuple[str, ...]) -> tuple[str, ...]:
    """Unclaimed technology names, less what another check has already answered for."""
    spoken = tuple(_HYPHEN.sub(" ", source) for source in sources)
    said = frozenset(token for text in (*spoken, unit_words(sources)) for token in tokenize(text))
    singulars = {
        token[:-1] for token in said if len(token) >= _PLURAL_LENGTH and token.endswith("s")
    }
    unclaimed = unclaimed_terms(_HYPHEN.sub(" ", draft), said | singulars)

    return tuple(token for token in unclaimed if not _is_judged(token, figures))


def _is_judged(token: str, figures: tuple[str, ...]) -> bool:
    number = _LEADING_FIGURE.match(token)
    reported = number is not None and number.group(0) in figures
    worded = any(pattern.fullmatch(token) for _, pattern in (*LEVEL_CLAIMS, *SCOPE_CLAIMS))

    return reported or worded or is_figure(token) or _BARE_FIGURE.fullmatch(token) is not None
