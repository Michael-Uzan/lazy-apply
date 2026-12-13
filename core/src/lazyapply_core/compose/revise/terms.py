"""Which words a user may push, and which moves code would suggest.

``EMPHASIZE`` is the one move that takes a word, and a free word would be a
free instruction to a model. So the word comes from a list code builds from the
evidence, and a term with nothing behind it is not on the list: the user cannot
ask for it, because there is no button, rather than the service checking
afterwards. ``compose.vocab`` answers a different question -- "did the model
invent a technology" -- over the whole pack, which is right there and wrong
here, where pushing Python under an employer whose cited blocks never mention
it would make a line claim something its sources do not say.

``emphasis_terms`` and ``suggestions`` share ``_role_terms`` and the same
"allowed under this position" rule, so a suggested button is always one the
term list allows. They were once going to be written apart; a suggestion the
service then refused is worse than no suggestion.

A role term is a tag the candidate has written anywhere that the posting also
names, compared with punctuation squashed out so "Node.js" in a requirement and
``nodejs`` in a tag are one technology.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict

from lazyapply_core.compose.revise.locate import Slot
from lazyapply_core.compose.revise.locate import slots as page_slots
from lazyapply_core.compose.vocab import tokenize
from lazyapply_core.domain import (
    CvContent,
    Evidence,
    Move,
    Requirement,
    Revision,
    Role,
    Target,
    TargetKind,
)

_NOT_NAME = re.compile(r"[^a-z0-9+#]")


class GreyedTerm(BaseModel):
    """A term the posting asks for that this position cannot back."""

    model_config = ConfigDict(frozen=True)

    term: str
    reason: str


class TermList(BaseModel):
    """What may be pushed under one position, and what may not and why."""

    model_config = ConfigDict(frozen=True)

    allowed: tuple[str, ...]
    greyed: tuple[GreyedTerm, ...]


class Suggestion(BaseModel):
    """A move code thinks worth trying, and why."""

    model_config = ConfigDict(frozen=True)

    revision: Revision
    reason: str


def emphasis_terms(
    position_id: str,
    *,
    content: CvContent,
    evidence: Mapping[str, Evidence],
    role: Role,
) -> TermList:
    """The terms that may be pushed under ``position_id``.

    Allowed is the tags of the blocks that position's lines cite, plus any term
    the posting names that those blocks' prose carries. Greyed is every other
    term the posting names.

    Raises:
        ValueError: if no line on the page belongs to ``position_id``.
    """
    slots = [slot for slot in page_slots(content, evidence) if slot.position_id == position_id]
    if not slots:
        raise ValueError(f"no line of {position_id!r} is on this CV")

    cited = _cited_blocks(slots, evidence)
    role_terms = _role_terms(role, evidence)
    tags = {tag for block in cited for tag in block.tags}
    carried = {term for term in role_terms if any(_carries(block, term) for block in cited)}
    allowed = tags | carried

    label = cited[0].context or position_id
    greyed = tuple(
        GreyedTerm(term=term, reason=f"no evidence for this under {label}")
        for term in sorted(set(role_terms) - allowed)
    )

    return TermList(allowed=tuple(sorted(allowed)), greyed=greyed)


def page_terms(content: CvContent, *, evidence: Mapping[str, Evidence], role: Role) -> TermList:
    """The terms that may be pushed in the summary.

    The summary is written from the page's lines, so a term is allowed when any
    position on the page may be pushed on it, and greyed otherwise.
    """
    positions = dict.fromkeys(slot.position_id for slot in page_slots(content, evidence))
    allowed = {
        term
        for position_id in positions
        for term in emphasis_terms(
            position_id, content=content, evidence=evidence, role=role
        ).allowed
    }
    greyed = tuple(
        GreyedTerm(term=term, reason="no line on this CV can back it")
        for term in sorted(set(_role_terms(role, evidence)) - allowed)
    )

    return TermList(allowed=tuple(sorted(allowed)), greyed=greyed)


def suggestions(
    content: CvContent,
    *,
    evidence: Mapping[str, Evidence],
    role: Role,
) -> tuple[Suggestion, ...]:
    """Moves worth offering, computed from the page and never by a model.

    The longest line is offered ``SHORTER``. Each term the posting names, that
    some position can back and the page never says, is offered ``EMPHASIZE`` on
    a line that already cites a block carrying it, in the posting's order.
    """
    slots = page_slots(content, evidence)
    if not slots:
        return ()

    longest = max(slots, key=lambda slot: len(slot.bullet.text))
    found = [
        Suggestion(
            revision=Revision(target=_bullet_target(longest), move=Move.SHORTER),
            reason="the longest line on the page",
        )
    ]

    on_page = _keys(" ".join([content.summary, *(slot.bullet.text for slot in slots)]))
    for term, requirement in _role_terms(role, evidence).items():
        if _key(term) in on_page:
            continue
        slot = _slot_for(term, slots, evidence, content, role)
        if slot is None:
            continue
        reason = f"the posting asks for {requirement.text.lower()}; the page never says {term}"
        revision = Revision(target=_bullet_target(slot), move=Move.EMPHASIZE, term=term)
        found.append(Suggestion(revision=revision, reason=reason))

    return tuple(found)


def _slot_for(
    term: str,
    slots: list[Slot],
    evidence: Mapping[str, Evidence],
    content: CvContent,
    role: Role,
) -> Slot | None:
    """The line to push ``term`` on: one that cites a block carrying it, in a
    position the term list allows."""
    for slot in slots:
        allowed = emphasis_terms(slot.position_id, content=content, evidence=evidence, role=role)
        cites_it = any(_carries(evidence[eid], term) for eid in slot.bullet.evidence_ids)
        if term in allowed.allowed and cites_it:
            return slot

    return None


def _cited_blocks(slots: list[Slot], evidence: Mapping[str, Evidence]) -> list[Evidence]:
    ids = dict.fromkeys(eid for slot in slots for eid in slot.bullet.evidence_ids)
    return [evidence[eid] for eid in ids]


def _role_terms(role: Role, evidence: Mapping[str, Evidence]) -> dict[str, Requirement]:
    """Tags the candidate has written that the posting names, each paired with
    the first requirement that names it, must-haves first."""
    tags = sorted({tag for block in evidence.values() for tag in block.tags})
    ordered = (*role.must_haves, *role.nice_to_haves)

    found: dict[str, Requirement] = {}
    for requirement in ordered:
        named = _keys(requirement.text)
        for tag in tags:
            if tag not in found and _key(tag) in named:
                found[tag] = requirement

    return found


def _carries(block: Evidence, term: str) -> bool:
    key = _key(term)
    return key in {_key(tag) for tag in block.tags} or key in _keys(block.composed_text)


def _bullet_target(slot: Slot) -> Target:
    return Target(kind=TargetKind.BULLET, position_id=slot.position_id, index=slot.place)


def _key(word: str) -> str:
    return _NOT_NAME.sub("", word.lower())


def _keys(text: str) -> frozenset[str]:
    return frozenset(key for token in tokenize(text) if (key := _key(token)))
