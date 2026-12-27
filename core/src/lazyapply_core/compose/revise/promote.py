"""Writing a link-line project onto the page as a full entry.

``PROMOTE`` is the one move that adds lines instead of changing them, so it is
the one that needs the first draft's whole path: ``floor.promote`` plans the
project from its first blocks, the composer writes it, ``build_content`` lays
it out, and the same two checks a revised line gets (grounded, and cited only
from what it was shown) judge it. ``fill.fill_projects`` does this for a first
draft; it cannot be reused whole because it renders after every project, and a
revision renders once, in the service, after the summary has been settled.

This module returns the new page and what the fit must protect. It does not
settle the summary or check coverage -- ``run._settle`` does, as for every
other move -- which is also why it takes its inputs one by one instead of
``Materials``: ``run`` imports this module, not the other way round.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.floor import promote
from lazyapply_core.compose.keys import position_key
from lazyapply_core.compose.revise import apply
from lazyapply_core.compose.revise.locate import find_entry, link_position
from lazyapply_core.compose.revise.offered import verify_offered
from lazyapply_core.compose.revise.refused import RevisionRefused
from lazyapply_core.compose.verify.content import verify_content
from lazyapply_core.compose.vocab import build_vocabulary
from lazyapply_core.domain import CvContent, Evidence, EvidenceKind, Profile, Role, SelectionPlan


@dataclass(frozen=True)
class Promoted:
    """The page with the project on it, and what the service must carry along."""

    content: CvContent
    keep: frozenset[str]
    """The new lines' texts, which the trim may not remove."""

    position_key: str
    """The project's key for the manifest, as a first draft would have written it."""


def promote_to_page(
    content: CvContent,
    position_id: str,
    *,
    role: Role,
    profile: Profile,
    evidence: Mapping[str, Evidence],
    composer: Composer,
) -> Promoted:
    """``content`` with ``position_id``'s project written out in full.

    Raises:
        RevisionRefused: the project is already an entry, is not on the link
            line, has no evidence, or the composer wrote a line the checks reject.
    """
    place = _link_place(content, evidence, position_id)
    label = content.more_projects[place].label
    everything = tuple(evidence.values())
    empty = SelectionPlan(role_id=role.role_id, profile_version="")
    plan = promote(empty, position_id, profile=profile, evidence=everything)
    if plan is empty:
        raise RevisionRefused(f"there is no evidence under {label} to write a full entry from")

    position = plan.positions[-1]
    by_id = dict(evidence)
    lines = composer.write_position(position, evidence=by_id, profile=profile, role=role)
    entry = build_content(plan, bullets={position_id: lines}, summary="")
    own = tuple(
        block
        for block in everything
        if block.kind is EvidenceKind.PROJECT and block.position_id == position_id
    )
    found = (
        *(
            v
            for line in lines.bullets
            for v in verify_offered(line, offered=own, position_id=position_id)
        ),
        *verify_content(
            {position_id: lines},
            role=role,
            plan=plan,
            profile=profile,
            evidence=by_id,
            vocabulary=build_vocabulary(evidence=everything, profile=profile, role=role),
            content=entry,
        ),
    )
    if found or not entry.projects:
        detail = "; ".join(violation.detail for violation in found) or "it came out empty"
        raise RevisionRefused(f"a full entry for {label} could not be written: {detail}")

    page = apply.promote_project(content, entry.projects[0], label=label)
    kept = frozenset(bullet.text for bullet in entry.projects[0].bullets)
    key = position_key(position, by_id=by_id, model_id=composer.model_id)

    return Promoted(page, kept, key)


def _link_place(content: CvContent, evidence: Mapping[str, Evidence], position_id: str) -> int:
    try:
        return link_position(content, evidence, position_id)
    except ValueError as error:
        reason = str(error)
    try:
        section, index = find_entry(content, evidence, position_id)
    except ValueError:
        raise RevisionRefused(reason) from None
    label = getattr(content, section)[index].label
    if section == "projects":
        raise RevisionRefused(f"{label} is already a full entry")

    raise RevisionRefused(f"{label} is not a project")
