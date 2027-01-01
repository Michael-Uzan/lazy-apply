"""The one span on the page, and the sentence around it.

A composer is forbidden to write a duration, so where the summary opens with
years of experience, code writes those words and the model continues them.

The number is the candidate's own, declared in ``profile.json``. It was
computed from employment dates first, counting each job a met must-have cited.
On a real career that counted a job from an unrelated field, which partly
matched one soft must-have, and left out relevant jobs nothing happened to
cite. Dates say when someone worked, not which field the work belongs to.
"""

from __future__ import annotations

import re

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.cache import TitleCache
from lazyapply_core.compose.keys import pick_key
from lazyapply_core.compose.schema import PickedTitle
from lazyapply_core.domain import Profile, Role

MIN_YEARS = 3
"""Below it the number undersells, and the summary is written without one."""

_LEADING = " \n\t,.;:-–—…"
"""What a continuation may open with that must not follow the opening."""

_STORED_OPENING = re.compile(r".+? with \d+\+ years of experience")
"""``summary_opening``, read back. Nothing else can match it: a model may not write a duration."""

_REWORDED_TAIL = re.compile(r"^with\s+(?:\d+\+?\s+years\s+of\s+)?experience\b", re.IGNORECASE)
"""A duration phrase after a repeated title, with or without the number."""


def opening_for(
    role: Role,
    profile: Profile,
    *,
    composer: Composer,
    cache: TitleCache | None = None,
) -> str:
    """The opening for this posting, or ``""``.

    The model chooses an entry; the title and the number are copied from it.
    A short entry that fits yields nothing rather than a longer one that does
    not, and no call is made when no entry could be used.
    """
    targets = profile.looking_for
    if not any(target.years >= MIN_YEARS for target in targets):
        return ""

    titles = tuple(target.title for target in targets)
    picked = _picked(role, titles, composer=composer, cache=cache)

    return _opening_of(picked, profile)


def _opening_of(picked: PickedTitle, profile: Profile) -> str:
    targets = profile.looking_for
    if picked.entry is None or not 1 <= picked.entry <= len(targets):
        return ""

    target = targets[picked.entry - 1]
    if target.years < MIN_YEARS:
        return ""

    return summary_opening(target.title, target.years)


def _without_repeat(opening: str, rest: str) -> str:
    """``rest`` minus a copy of the opening, of its end from "with", or of its title.

    A model told not to repeat the title still sometimes does, rewording the
    rest ("Title with experience building"), which matches neither copy above.
    """
    tail = opening[opening.rfind(" with ") + 1 :]
    for repeated in (opening, tail):
        if rest.lower().startswith(repeated.lower()):
            return rest[len(repeated) :].lstrip(_LEADING)

    title = opening[: opening.rfind(" with ")]
    after_title = rest[len(title) :]
    if not title or not rest.lower().startswith(title.lower()):
        return rest
    if after_title[:1].isalnum():
        return rest

    return _REWORDED_TAIL.sub("", after_title.lstrip(_LEADING), count=1).lstrip(_LEADING)


def _picked(
    role: Role,
    titles: tuple[str, ...],
    *,
    composer: Composer,
    cache: TitleCache | None,
) -> PickedTitle:
    """The cached answer for this posting and list, else a fresh one."""
    key = pick_key(role.role_id, titles, model_id=composer.model_id)
    stored = cache.get(key) if cache is not None else None
    if stored is not None:
        return stored

    picked = composer.pick_title(role, titles)
    if cache is not None:
        cache.put(key, picked)

    return picked


def summary_opening(title: str, years: int) -> str:
    """The words the summary starts with."""
    return f"{title} with {years}+ years of experience"


def stored_opening(summary: str) -> str:
    """The opening a stored ``summary`` starts with, or ``""``.

    Read from the words themselves, so a later change of model or of the profile does not
    touch a CV already written. Review used to look the title up again in the cache, whose key
    holds the writing model: after a change of model the lookup missed, and another answer
    replaced the opening while the user was changing something else.
    """
    found = _STORED_OPENING.match(summary)

    return found.group() if found else ""


def join_summary(opening: str, rest: str) -> str:
    """The opening and the model's continuation, as one paragraph.

    Never fails and never rewrites a word. A continuation that starts with a
    capital becomes its own sentence, because lowercasing it would turn
    "React" into "react".
    """
    if not opening:
        return rest

    rest = _without_repeat(opening, rest.lstrip(_LEADING))

    if not rest:
        return f"{opening}."

    separator = " " if rest[0].islower() else ". "

    return f"{opening}{separator}{rest}"
