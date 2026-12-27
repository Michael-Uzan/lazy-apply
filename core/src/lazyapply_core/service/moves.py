"""What a user may do to this CV right now, drawn without a model.

The interface's buttons and the service's refusals must not disagree, so this
asks the same questions the service does, of the same page: a bullet is
offered ``DROP`` only if dropping it leaves every must-have answered and the
job a line; ``EMPHASIZE`` only where ``compose.revise.terms`` has a term to
offer; ``DIFFERENT_EXAMPLE`` only where the position has a block the page does
not already show. A move the service would refuse is left off rather than
offered and then failed -- the menu is the place a user learns what is
possible, and an error on a button teaches nothing.

The one exception is the greyed terms, which are returned with their reasons:
the posting named them, so the user is owed the explanation.
"""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict

from lazyapply_core.compose.experience import cached_opening_for
from lazyapply_core.compose.revise import apply
from lazyapply_core.compose.revise.coverage import unanswered
from lazyapply_core.compose.revise.locate import entry_position, link_position
from lazyapply_core.compose.revise.phrases import omit_phrases
from lazyapply_core.compose.revise.terms import (
    Suggestion,
    TermList,
    emphasis_terms,
    page_terms,
    suggestions,
)
from lazyapply_core.domain import (
    ALLOWED_MOVES,
    CvContent,
    CvEntry,
    Evidence,
    EvidenceKind,
    Move,
    Profile,
    Role,
    Target,
    TargetKind,
)
from lazyapply_core.service.deps import Deps
from lazyapply_core.service.stored import revisable_cv


class TargetMoves(BaseModel):
    """One thing on the page, and the moves open on it."""

    model_config = ConfigDict(frozen=True)

    target: Target
    label: str
    """The words a person recognises it by: the line itself, a project's name."""

    moves: tuple[Move, ...]
    terms: TermList | None
    """What ``EMPHASIZE`` may be given here, and what is greyed and why."""

    phrases: tuple[str, ...] = ()
    """What ``OMIT`` may be given here: the names the summary actually carries."""


class Moves(BaseModel):
    model_config = ConfigDict(frozen=True)

    targets: tuple[TargetMoves, ...]
    suggestions: tuple[Suggestion, ...]


def available_moves(
    plan_key: str, *, profile: Profile, evidence: Mapping[str, Evidence], deps: Deps
) -> Moves:
    """Every target on the live version, with the moves that would be accepted.

    Raises:
        RevisionRefused: no revisable CV is stored under ``plan_key``.
    """
    stored = revisable_cv(plan_key, evidence, deps=deps, profile_id=profile.profile_id)
    content, role = stored.content, stored.manifest.role
    summary_terms = page_terms(content, evidence=evidence, role=role)
    opening = cached_opening_for(role, profile, composer=deps.composer, cache=deps.titles)
    phrases = (
        ()
        if opening is None
        else omit_phrases(content, evidence=evidence, profile=profile, opening=opening)
    )
    found = [
        TargetMoves(
            target=Target(kind=TargetKind.SUMMARY),
            label="Summary",
            moves=tuple(
                _ordered(
                    TargetKind.SUMMARY, with_term=bool(summary_terms.allowed), omit=bool(phrases)
                )
            ),
            terms=summary_terms,
            phrases=phrases,
        )
    ]
    for section in ("experience", "projects"):
        for entry in getattr(content, section):
            found.extend(_entry_targets(content, entry, section, evidence, role))
    found.extend(_link_line_targets(content, evidence))

    return Moves(
        targets=tuple(found),
        suggestions=suggestions(content, evidence=evidence, role=role),
    )


def _entry_targets(
    content: CvContent, entry: CvEntry, section: str, evidence: Mapping[str, Evidence], role: Role
) -> list[TargetMoves]:
    position_id = entry_position(entry, evidence)
    if position_id is None:
        return []

    terms = emphasis_terms(position_id, content=content, evidence=evidence, role=role)
    shown = {eid for bullet in content.all_bullets for eid in bullet.evidence_ids}
    has_other = any(
        block.position_id == position_id and block.evidence_id not in shown
        for block in evidence.values()
    )
    found: list[TargetMoves] = []
    for place, bullet in enumerate(entry.bullets):
        target = Target(kind=TargetKind.BULLET, position_id=position_id, index=place)
        moves = [
            move
            for move in _ordered(TargetKind.BULLET, with_term=bool(terms.allowed))
            if (move is not Move.DIFFERENT_EXAMPLE or has_other)
            and (
                move is not Move.DROP or _may_drop(content, entry, section, target, evidence, role)
            )
        ]
        found.append(TargetMoves(target=target, label=bullet.text, moves=tuple(moves), terms=terms))

    if section == "projects":
        project = Target(kind=TargetKind.PROJECT, position_id=position_id)
        gone = apply.drop_project(content, evidence, project)
        allowed = () if unanswered(content, gone, role) else (Move.DROP,)
        found.append(TargetMoves(target=project, label=entry.label, moves=allowed, terms=None))

    return found


def _link_line_targets(content: CvContent, evidence: Mapping[str, Evidence]) -> list[TargetMoves]:
    """``PROMOTE`` for each project named only on the link line.

    Asked of ``link_position`` and the evidence, the two things the service
    asks, so a name two entries share, or one with nothing to write from, is
    left off rather than offered and refused.
    """
    found: list[TargetMoves] = []
    positions = {
        block.position_id for block in evidence.values() if block.kind is EvidenceKind.PROJECT
    }
    for position_id in sorted(positions):
        try:
            place = link_position(content, evidence, position_id)
        except ValueError:
            continue
        target = Target(kind=TargetKind.PROJECT, position_id=position_id)
        label = content.more_projects[place].label
        found.append(TargetMoves(target=target, label=label, moves=(Move.PROMOTE,), terms=None))

    return found


def _may_drop(
    content: CvContent,
    entry: CvEntry,
    section: str,
    target: Target,
    evidence: Mapping[str, Evidence],
    role: Role,
) -> bool:
    if section == "experience" and len(entry.bullets) == 1:
        return False

    return not unanswered(content, apply.drop_bullet(content, evidence, target), role)


def _ordered(kind: TargetKind, *, with_term: bool, omit: bool = False) -> list[Move]:
    """The kind's moves in menu order, ``EMPHASIZE`` and ``OMIT`` only with a list.

    ``PROMOTE`` is never here: a bullet or an entry cannot take it, and the
    link-line targets are built with it by ``_link_line_targets``."""
    return [
        move
        for move in Move
        if move in ALLOWED_MOVES[kind]
        and move is not Move.PROMOTE
        and (move is not Move.EMPHASIZE or with_term)
        and (move is not Move.OMIT or omit)
    ]
