"""Content checks, run before anything is rendered.

Phase 1 verified that the matching model cited blocks that exist. This
verifies that the prose says only what those blocks say -- a different and
harder guarantee, and the one ``docs/phase-2-design.md`` calls the highest
value in the document:

    Evidence reads "cut manual triage 60%", the CV reads "65%". A reader
    cannot detect it, and it is the failure that makes the whole system
    untrustworthy. It is also a regex and a set membership test.

Checks live in separate modules by what they read, not by severity:
citations and coverage here (they read ids), prose checks in ``prose.py``
(they read text), hard facts in ``facts.py`` (they read the plan). This
module is the only caller of the others, so there is one place that answers
"what is checked" -- and the one place that fixes their order.

Everything is returned rather than raised. The graph repairs what it can and
the pipeline fails on what is left -- see ``domain.violation`` for why that
distinction has to survive.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.compose.verify.facts import verify_facts
from lazyapply_core.compose.verify.prose import verify_prose, verify_summary
from lazyapply_core.domain import (
    CvContent,
    Evidence,
    Profile,
    RequirementKind,
    Role,
    SelectionPlan,
    Violation,
    ViolationKind,
)


def verify_content(
    bullets: Mapping[str, PositionBullets],
    *,
    role: Role,
    plan: SelectionPlan,
    profile: Profile,
    evidence: Mapping[str, Evidence],
    vocabulary: frozenset[str],
    content: CvContent | None = None,
    summary: str | None = None,
    trimmed: bool = False,
) -> tuple[Violation, ...]:
    """Every content check, in one pass.

    Args:
        bullets: what was written, keyed by ``position_id``.
        role: the posting, for requirement kinds.
        plan: what was asked for, and the source of every hard fact.
        profile: the verbatim facts the plan's own headings are checked
            against -- the second link of the hard-fact chain.
        evidence: every block in the pack, by id.
        vocabulary: the closed set of technologies anyone has claimed,
            from ``compose.vocab``. An empty set disables the term check,
            which is what the citation and coverage tests pass.
        content: the assembled page, where there is one. Optional because
            this function runs twice: once on the bullets, before the bridge
            has anything to assemble, and once after. Passing an empty
            ``CvContent`` instead of ``None`` would report every planned
            heading as missing from a page that does not exist yet.
        summary: the opening paragraph as it will be printed. ``None`` skips
            its check, for the recheck after trimming, which rewrites nothing.
        trimmed: the bullets are what survived the trim loop, so a must-have
            is needed once on the page rather than under every position.

    The order is deliberate. Citations run first: an uncited line has no
    blocks for the number or term checks to read, so its prose violations
    would be meaningless noise beside the one that matters.

    One function rather than two call sites, which is the property this
    module's docstring claims: a second entry point in the graph would make
    "there is one place that answers what is checked" false the first time
    someone added a check to only one of them.
    """
    summary_violations: tuple[Violation, ...] = ()
    if summary is not None:
        model_part = summary.removeprefix(plan.summary_opening)
        summary_violations = verify_summary(model_part, bullets)

    return (
        *_citations(bullets, evidence=evidence),
        *summary_violations,
        *verify_prose(bullets, evidence=evidence, vocabulary=vocabulary),
        *_coverage(bullets, plan=plan, role=role, trimmed=trimmed),
        *(verify_facts(content, plan=plan, profile=profile) if content is not None else ()),
    )


def _citations(
    bullets: Mapping[str, PositionBullets], *, evidence: Mapping[str, Evidence]
) -> tuple[Violation, ...]:
    """Every id a bullet cites must be a block that exists, and there must be
    at least one.

    The empty case is checked as well as the unknown case because a bullet
    with no citation is not a bullet with a weak citation -- it is prose with
    nothing behind it, and every later check reads the cited blocks to do its
    work. An uncited line silently passes the number and term checks.
    """
    violations: list[Violation] = []
    for position_id, written in bullets.items():
        for bullet in written.bullets:
            if not bullet.evidence_ids:
                violations.append(
                    _violation(
                        ViolationKind.CITATION,
                        position_id,
                        f"{bullet.requirement_id}: a line with no evidence cited",
                    )
                )
                continue
            violations.extend(
                _violation(
                    ViolationKind.CITATION,
                    position_id,
                    f"{bullet.requirement_id}: cites {evidence_id!r}, which is not in the pack",
                )
                for evidence_id in bullet.evidence_ids
                if evidence_id not in evidence
            )
    return tuple(violations)


def _coverage(
    bullets: Mapping[str, PositionBullets], *, plan: SelectionPlan, role: Role, trimmed: bool
) -> tuple[Violation, ...]:
    """Every must-have the plan asked for needs a line citing its evidence.

    Measured against the **plan**, not the report, and the difference matters
    now that ``quota.apply_quota`` exists. The design's wording was "every
    must-have scored STRONG or PARTIAL has at least one bullet", which was
    right when the plan carried every match; the quota now drops entries on
    purpose, by rank, to fit the page. A report-driven check would therefore
    fail every quota'd CV -- a verifier failing the design rather than the
    document.

    What is left is still the guarantee worth having: the composer wrote what
    it was asked for. A requirement the *code* dropped is a decision; a
    requirement the *model* dropped is a page missing evidence the verdict
    rests on.

    Must-haves only: the nice-to-haves do not justify the verdict, and
    failing on a trimmed one would make every tight CV unverifiable. A
    requirement scored NONE never reaches the plan at all, so its absence
    from the page costs nothing here.

    Before trimming, each position's entry is checked: the composer was asked
    for that line. After it, each requirement is checked once. Dropping a
    second showing of a must-have is the trim loop doing its job, and failing
    on it threw away a CV that still justified its verdict.
    """
    written = _written_pairs(bullets)
    wanted = _must_haves(plan, role)
    if trimmed:
        merged: dict[str, set[str]] = {}
        for requirement_id, evidence_ids in wanted:
            merged.setdefault(requirement_id, set()).update(evidence_ids)
        wanted = [(requirement_id, tuple(sorted(ids))) for requirement_id, ids in merged.items()]

    return tuple(
        _violation(
            ViolationKind.COVERAGE,
            "",
            f"{requirement_id} is in the plan but no line on the page cites "
            f"the evidence chosen for it",
        )
        for requirement_id, evidence_ids in wanted
        if not any((requirement_id, evidence_id) in written for evidence_id in evidence_ids)
    )


def must_haves_by_line(
    bullets: Mapping[str, PositionBullets], *, plan: SelectionPlan, role: Role
) -> dict[str, frozenset[str]]:
    """Which must-haves each written line shows, keyed by its text.

    The trim loop's view of ``_coverage``, from the same definition, so it
    cannot drop a line the recheck is about to ask for.
    """
    wanted = {
        (requirement_id, evidence_id)
        for requirement_id, evidence_ids in _must_haves(plan, role)
        for evidence_id in evidence_ids
    }

    return {
        bullet.text: frozenset(
            bullet.requirement_id
            for evidence_id in bullet.evidence_ids
            if (bullet.requirement_id, evidence_id) in wanted
        )
        for written in bullets.values()
        for bullet in written.bullets
    }


def _must_haves(plan: SelectionPlan, role: Role) -> list[tuple[str, tuple[str, ...]]]:
    """Every planned must-have, with the evidence chosen for it."""
    kinds = {requirement.id: requirement.kind for requirement in role.requirements}

    return [
        (entry.requirement_id, entry.evidence_ids)
        for entry in plan.entries
        if kinds.get(entry.requirement_id) is RequirementKind.MUST_HAVE
    ]


def _written_pairs(bullets: Mapping[str, PositionBullets]) -> frozenset[tuple[str, str]]:
    """Every (requirement_id, evidence_id) the page actually carries.

    Pairs rather than two sets: a line that answers the right requirement
    from the wrong block does not cover it, and a line that cites the right
    block for a different requirement does not either.
    """
    return frozenset(
        (bullet.requirement_id, evidence_id)
        for written in bullets.values()
        for bullet in written.bullets
        for evidence_id in bullet.evidence_ids
    )


def _violation(kind: ViolationKind, position_id: str, detail: str) -> Violation:
    return Violation(kind=kind, detail=detail, position_id=position_id)
