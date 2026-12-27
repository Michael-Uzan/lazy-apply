"""One move on a stored page: ask, check, and return the new page or refuse.

This is the whole of "revise" that needs a model and none of it that needs a
disk or a renderer. ``service.revise`` loads the stored version, calls this,
renders the answer and stores it; keeping those apart is what lets every
refusal here be tested with a page in memory and a composer that answers
whatever the test needs it to.

Three rules shape it, each one learnt from the first draft's shape rather than
from the plan:

- **Nothing is cached here.** A fresh answer is returned in ``Revised`` and the
  service writes it only after the page has rendered and fitted. The cache is
  read back without asking the model again, so an answer written before the
  checks finished would repeat a refusal forever -- the lesson ``nodes.persist``
  already records for bullets.
- **A revised line is checked against what it was shown**, not only against the
  pack. ``verify_content`` asks whether a cited block exists, and a block from
  another employer does. ``verify_offered`` asks the narrower question.
- **A bullet move can make the summary stale**, so the summary is checked
  against the new page and rewritten only when that fails. A call per bullet
  move would spend money on prose the user did not touch.

``DROP`` makes no call at all: it is a tuple with one element fewer.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.cache import RevisionCache
from lazyapply_core.compose.experience import join_summary
from lazyapply_core.compose.keys import bullet_revision_key, summary_revision_key
from lazyapply_core.compose.revise import apply
from lazyapply_core.compose.revise.coverage import require_covered
from lazyapply_core.compose.revise.locate import Section, find_entry, link_position
from lazyapply_core.compose.revise.offered import verify_offered
from lazyapply_core.compose.revise.phrases import model_part, omit_phrases
from lazyapply_core.compose.revise.promote import promote_to_page
from lazyapply_core.compose.revise.refused import RevisionRefused
from lazyapply_core.compose.revise.terms import emphasis_terms, page_terms
from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets
from lazyapply_core.compose.verify.content import verify_content
from lazyapply_core.compose.verify.omitted import verify_omitted
from lazyapply_core.compose.verify.prose import verify_summary
from lazyapply_core.compose.vocab import build_vocabulary
from lazyapply_core.domain import (
    CvBullet,
    CvContent,
    CvEntry,
    Evidence,
    Move,
    Profile,
    Revision,
    Role,
    SelectionPlan,
    Target,
    TargetKind,
)

OtherBlocks = Callable[[str, str, frozenset[str]], tuple[Evidence, ...]]
"""(requirement id, position id, evidence ids already on the page) -> the blocks
``DIFFERENT_EXAMPLE`` may show, best first. Injected because choosing them needs
an embedder and a store, which this module has no business knowing about."""


@dataclass(frozen=True)
class Materials:
    """Everything a move reads that is not the page itself."""

    role: Role
    profile: Profile
    evidence: Mapping[str, Evidence]
    composer: Composer
    cache: RevisionCache
    opening: str
    """The summary's declared opening, or ``""``. Code's words, never written."""

    other_blocks: OtherBlocks


@dataclass(frozen=True)
class Revised:
    """The page after one move, and what the service should remember of it."""

    content: CvContent
    bullets: Mapping[str, ComposedBullet]
    summaries: Mapping[str, ComposedSummary]
    """Answers a model just gave, by cache key. Not yet stored: see the module."""

    cached: bool
    """True when every answer came from the cache. False for ``DROP``, which
    asked nothing."""

    keep: frozenset[str] = frozenset()
    """Lines the fit may not trim: the ones ``PROMOTE`` has just written."""

    position_keys: Mapping[str, str] = field(default_factory=dict)
    """Manifest keys of positions this page gained, by position id."""


@dataclass
class _Work:
    bullets: dict[str, ComposedBullet] = field(default_factory=dict)
    summaries: dict[str, ComposedSummary] = field(default_factory=dict)
    hits: int = 0

    def result(self, content: CvContent) -> Revised:
        asked = bool(self.bullets or self.summaries)

        return Revised(content, self.bullets, self.summaries, cached=self.hits > 0 and not asked)


def revise_content(content: CvContent, revision: Revision, *, materials: Materials) -> Revised:
    """The page with ``revision`` applied, or ``RevisionRefused``.

    Raises:
        RevisionRefused: the target is not on the page, the term is not one the
            evidence backs, the model's line is not grounded in what it was
            shown, or the page would lose a must-have it answered.
    """
    target = revision.target
    if target.kind is TargetKind.SUMMARY:
        return _revise_summary(content, revision, materials)

    if revision.move is Move.PROMOTE:
        return _promote(content, target, materials)

    section, entry = _entry(content, target, materials, linked=revision.move is Move.DROP)
    work = _Work()
    if target.kind is TargetKind.PROJECT:
        if section != "projects":
            raise RevisionRefused(f"{entry.label} is not a project")
        return _settle(
            content, apply.drop_project(content, materials.evidence, target), materials, work
        )

    place = _place(entry, target)
    if revision.move is Move.DROP:
        if section == "experience" and len(entry.bullets) == 1:
            raise RevisionRefused(
                f"that is the only line under {entry.label}; dropping it would remove the job"
            )
        return _settle(
            content, apply.drop_bullet(content, materials.evidence, target), materials, work
        )

    return _rewrite(content, revision, entry, entry.bullets[place], materials, work)


def _rewrite(
    content: CvContent,
    revision: Revision,
    entry: CvEntry,
    line: CvBullet,
    m: Materials,
    work: _Work,
) -> Revised:
    target, move = revision.target, revision.move
    position_id = target.position_id or ""
    if move is Move.EMPHASIZE:
        allowed = emphasis_terms(position_id, content=content, evidence=m.evidence, role=m.role)
        _require_term(revision.term, allowed.allowed, f"under {entry.label}")

    cited = _offered(content, move, line, entry, position_id, m)
    key = bullet_revision_key(
        role_id=m.role.role_id,
        requirement_id=line.requirement_id,
        text=line.text,
        cited=cited,
        move=move,
        term=revision.term,
        model_id=m.composer.model_id,
    )
    written = m.cache.get_bullet(key)
    if written is None:
        written = m.composer.revise_bullet(
            move,
            text=line.text,
            requirement_id=line.requirement_id,
            budget=line.budget,
            cited=cited,
            term=revision.term,
            role=m.role,
        )
        work.bullets[key] = written
    else:
        work.hits += 1

    _require_grounded(written, cited, position_id, m)
    after = apply.replace_bullet(
        content,
        m.evidence,
        target,
        text=written.text,
        evidence_ids=tuple(written.evidence_ids),
    )

    return _settle(content, after, m, work)


def _promote(content: CvContent, target: Target, m: Materials) -> Revised:
    promoted = promote_to_page(
        content,
        target.position_id or "",
        role=m.role,
        profile=m.profile,
        evidence=m.evidence,
        composer=m.composer,
    )
    settled = _settle(content, promoted.content, m, _Work())

    return dataclasses.replace(
        settled,
        keep=promoted.keep,
        position_keys={target.position_id or "": promoted.position_key},
    )


def _revise_summary(content: CvContent, revision: Revision, m: Materials) -> Revised:
    if revision.move is Move.EMPHASIZE:
        allowed = page_terms(content, evidence=m.evidence, role=m.role)
        _require_term(revision.term, allowed.allowed, "on this CV")
    if revision.move is Move.OMIT:
        phrases = omit_phrases(content, evidence=m.evidence, profile=m.profile, opening=m.opening)
        if revision.term not in phrases:
            raise RevisionRefused(f"the summary does not name {revision.term!r}")

    work = _Work()
    summary = _ask_summary(content, revision.move, revision.term, m, work)

    return work.result(apply.replace_summary(content, summary))


def _settle(before: CvContent, after: CvContent, m: Materials, work: _Work) -> Revised:
    """Coverage, then the summary, for a page whose bullets just changed."""
    require_covered(before, after, m.role)
    part = model_part(after.summary, m.opening)
    if verify_summary(part, _page(after)):
        after = apply.replace_summary(after, _ask_summary(after, Move.REGENERATE, None, m, work))

    return work.result(after)


def _ask_summary(
    content: CvContent, move: Move, term: str | None, m: Materials, work: _Work
) -> str:
    """The summary after ``move``, verified against ``content``'s lines."""
    part = model_part(content.summary, m.opening)
    lines = _lines(content)
    key = summary_revision_key(
        role_id=m.role.role_id,
        text=part,
        bullets=tuple(line.text for line in lines),
        opening=m.opening,
        move=move,
        term=term,
        model_id=m.composer.model_id,
    )
    written = m.cache.get_summary(key)
    if written is None:
        written = m.composer.revise_summary(
            move,
            text=part,
            bullets=lines,
            term=term,
            role=m.role,
            profile=m.profile,
            opening=m.opening,
        )
        work.summaries[key] = written
    else:
        work.hits += 1

    found = verify_summary(written.text, _page(content))
    if move is Move.OMIT and term is not None:
        found = (*found, *verify_omitted(written.text, term))
    if found:
        raise RevisionRefused("; ".join(violation.detail for violation in found))

    return join_summary(m.opening, written.text)


def _offered(
    content: CvContent,
    move: Move,
    line: CvBullet,
    entry: CvEntry,
    position_id: str,
    m: Materials,
) -> tuple[Evidence, ...]:
    """What the model may draw on, chosen by code."""
    if move is not Move.DIFFERENT_EXAMPLE:
        return tuple(m.evidence[evidence_id] for evidence_id in line.evidence_ids)

    taken = frozenset(eid for bullet in content.all_bullets for eid in bullet.evidence_ids)
    others = m.other_blocks(line.requirement_id, position_id, taken)
    if not others:
        raise RevisionRefused(
            f"there is no other evidence under {entry.label} to draw a different example from"
        )

    return others


def _require_grounded(
    written: ComposedBullet, cited: tuple[Evidence, ...], position_id: str, m: Materials
) -> None:
    """Every check a first draft gets, plus that it cites only what it was shown."""
    vocabulary = build_vocabulary(evidence=m.evidence.values(), profile=m.profile, role=m.role)
    empty = SelectionPlan(role_id=m.role.role_id, profile_version="")
    found = (
        *verify_offered(written, offered=cited, position_id=position_id),
        *verify_content(
            {position_id: PositionBullets(bullets=[written])},
            role=m.role,
            plan=empty,
            profile=m.profile,
            evidence=m.evidence,
            vocabulary=vocabulary,
        ),
    )
    if found:
        raise RevisionRefused("; ".join(violation.detail for violation in found))


def _require_term(term: str | None, allowed: tuple[str, ...], where: str) -> None:
    if term not in allowed:
        raise RevisionRefused(f"{term!r} is not a term the evidence backs {where}")


def _entry(
    content: CvContent, target: Target, m: Materials, *, linked: bool = False
) -> tuple[Section, CvEntry]:
    position_id = target.position_id or ""
    try:
        section, index = find_entry(content, m.evidence, position_id)
    except ValueError as error:
        if linked and _on_link_line(content, m, position_id):
            raise RevisionRefused(
                f"{position_id} is only named on the link line; promote it to drop it"
            ) from error
        raise RevisionRefused(str(error)) from error
    entry: CvEntry = getattr(content, section)[index]

    return section, entry


def _on_link_line(content: CvContent, m: Materials, position_id: str) -> bool:
    try:
        link_position(content, m.evidence, position_id)
    except ValueError:
        return False

    return True


def _place(entry: CvEntry, target: Target) -> int:
    place = target.index
    if place is None or place >= len(entry.bullets):
        raise RevisionRefused(f"{entry.label} has no line {place}")

    return place


def _lines(content: CvContent) -> tuple[ComposedBullet, ...]:
    return tuple(
        ComposedBullet(
            requirement_id=bullet.requirement_id,
            evidence_ids=list(bullet.evidence_ids),
            text=bullet.text,
        )
        for bullet in content.all_bullets
    )


def _page(content: CvContent) -> dict[str, PositionBullets]:
    """The page's lines in the shape ``verify_summary`` reads."""
    return {"page": PositionBullets(bullets=list(_lines(content)))}
