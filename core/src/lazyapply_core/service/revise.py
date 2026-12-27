"""Steering a finished CV: revise it, or take the revision back.

``revise_cv`` is the only path that stores a CV a model touched after it was
generated, so its order is the argument: load the live version, refuse past the
cap, apply the move (``compose.revise.run``), render and fit, check coverage
once more against what the trim loop left, and only then write -- the new
version, then the cache entries the model's answers earned. A refusal anywhere
before that leaves ``current`` where it was, and leaves the cache without an
answer that would otherwise repeat the refusal for ever.

A revision is a new version, never an edit: undo is moving the pointer, costs
nothing and returns the earlier PDF byte for byte. It goes to the version this
one was revised *from* (``CvManifest.parent``), not to the number below it --
after v1 -> v2 -> undo -> v3 the number below v3 is a revision the user took
back. Redo is the mirror: the *newest* version whose parent is the live one,
so after v1 -> v2, undo, v3, undo, redo goes to v3 and not to the abandoned v2.
Both are read from the manifests on disk, so they survive a restart.

Takes loaded ``Profile`` and evidence, like the rest of ``service/``. WeasyPrint
is imported inside ``_fit``, as ``compose.nodes.render`` does, so importing the
service does not load its native libraries.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from lazyapply_core.compose.experience import opening_for
from lazyapply_core.compose.revise.coverage import must_have_ids, require_covered
from lazyapply_core.compose.revise.refused import RevisionRefused
from lazyapply_core.compose.revise.run import Materials, Revised, revise_content
from lazyapply_core.compose.store import StoredCv
from lazyapply_core.domain import (
    CvContent,
    CvManifest,
    Evidence,
    ManifestBullet,
    Profile,
    Revision,
    Role,
)
from lazyapply_core.service.alternatives import other_blocks_for
from lazyapply_core.service.deps import Deps
from lazyapply_core.service.stored import current_cv, revisable_cv

if TYPE_CHECKING:
    from lazyapply_core.compose.render.loop import FitResult


@dataclass(frozen=True)
class RevisedCv:
    version: int
    pdf: bytes
    content: CvContent
    revision: Revision

    reused: bool
    """True when the model's answer came from the cache, so nothing was paid."""


def revise_cv(
    plan_key: str,
    revision: Revision,
    *,
    profile: Profile,
    evidence: Mapping[str, Evidence],
    deps: Deps,
) -> RevisedCv:
    """Apply ``revision`` to the live version of ``plan_key`` as a new version.

    Raises:
        RevisionRefused: in a plain sentence, for every way a legal move can
            fail -- the cap, a term the evidence does not back, a line the
            checks reject, a page that will not fit, a must-have it would
            lose. The stored CV is unchanged.
    """
    stored = revisable_cv(plan_key, evidence, deps=deps, profile_id=profile.profile_id)
    _require_room(plan_key, deps)

    role = stored.manifest.role
    materials = Materials(
        role=role,
        profile=profile,
        evidence=evidence,
        composer=deps.composer,
        cache=deps.revisions,
        opening=opening_for(role, profile, composer=deps.composer, cache=deps.titles),
        other_blocks=other_blocks_for(role=role, profile=profile, evidence=evidence, deps=deps),
    )
    revised = revise_content(stored.content, revision, materials=materials)
    fit = _fit(profile, role, before=stored.content, revised=revised)

    version = deps.cvs.put(
        plan_key,
        pdf=fit.rendered.pdf,
        html=fit.html,
        content=fit.content,
        manifest=_manifest(stored, fit.content, evidence, revised.position_keys),
    )
    for key, bullet in revised.bullets.items():
        deps.revisions.put_bullet(key, bullet)
    for key, summary in revised.summaries.items():
        deps.revisions.put_summary(key, summary)

    return RevisedCv(version, fit.rendered.pdf, fit.content, revision, reused=revised.cached)


def undo_cv(plan_key: str, *, deps: Deps, profile_id: str) -> StoredCv:
    """Make the version the live one was revised from live again.

    One step, and nothing is deleted: the revision stays on disk, counts toward
    the cap, and a later revision numbers past it.

    Raises:
        RevisionRefused: there is no CV, it belongs to another profile, or the
            live one is the first version.
    """
    live = current_cv(plan_key, deps=deps, profile_id=profile_id)
    if live.manifest.parent is None:
        raise RevisionRefused("this is the first version of the CV, so there is nothing to undo")

    restored = deps.cvs.checkout(plan_key, live.manifest.parent)
    if restored is None:
        raise RevisionRefused(
            f"version {live.manifest.parent}, which this was revised from, can no longer be read"
        )

    return restored


def redo_cv(plan_key: str, *, deps: Deps, profile_id: str) -> StoredCv:
    """Make live the newest version revised from the live one.

    No model call and nothing written but the pointer, like undo.

    Raises:
        RevisionRefused: there is no CV, it belongs to another profile, or no
            version was revised from the live one.
    """
    live = current_cv(plan_key, deps=deps, profile_id=profile_id)
    children = [
        number
        for number in deps.cvs.versions(plan_key)
        if (stored := deps.cvs.get(plan_key, number)) is not None
        and stored.manifest.parent == live.version
    ]
    if not children:
        raise RevisionRefused("this is the newest version of the CV, so there is nothing to redo")

    restored = deps.cvs.checkout(plan_key, max(children))
    if restored is None:
        raise RevisionRefused(f"version {max(children)} can no longer be read")

    return restored


def _require_room(plan_key: str, deps: Deps) -> None:
    made = len(deps.cvs.versions(plan_key)) - 1
    allowed = deps.limits.max_revisions
    if made >= allowed:
        raise RevisionRefused(
            f"a CV can be revised at most {allowed} times and this one has been; "
            f"undoing does not count, but the versions already made do -- generate it again"
        )


def _fit(profile: Profile, role: Role, *, before: CvContent, revised: Revised) -> FitResult:
    """Render ``after``, trimming as a first draft is, and refuse if it cannot.

    The trim loop drops the weakest line it may, so a revision that adds words
    can cost the page a different line; coverage is asked again of whatever
    survived. ``covers`` is the loop's own protection read off the page: the
    stored CV has no plan to read it from. ``revised.keep`` is what a promoted
    project's lines are protected by, or the trim would cut them back out.
    """
    from lazyapply_core.compose.render.loop import render_to_fit

    after = revised.content
    musts = must_have_ids(role)
    covers = {line.text: frozenset({line.requirement_id} & musts) for line in after.all_bullets}
    fit = render_to_fit(profile, after, covers=covers, keep=revised.keep)
    if fit.violations:
        detail = "; ".join(violation.detail for violation in fit.violations)
        raise RevisionRefused(f"that will not lay out on one page: {detail}")
    require_covered(before, fit.content, role)

    return fit


def _manifest(
    stored: StoredCv,
    content: CvContent,
    evidence: Mapping[str, Evidence],
    gained: Mapping[str, str],
) -> CvManifest:
    """The old manifest, with this page's lines, a new time, and its parent.

    A line's ``position_key`` is its position's, which a revision does not
    change: ``DIFFERENT_EXAMPLE`` draws only on the same position's blocks.
    ``gained`` holds the keys of a project ``PROMOTE`` has just added.
    """
    keys = {
        evidence[line.evidence_id].position_id: line.position_key
        for line in stored.manifest.bullets
        if line.evidence_id in evidence
    } | dict(gained)
    lines = tuple(
        ManifestBullet(
            requirement_id=bullet.requirement_id,
            evidence_id=evidence_id,
            position_key=keys[evidence[evidence_id].position_id],
        )
        for bullet in content.all_bullets
        for evidence_id in bullet.evidence_ids
    )
    created = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")

    return stored.manifest.model_copy(
        update={"bullets": lines, "created_at": created, "parent": stored.version}
    )
