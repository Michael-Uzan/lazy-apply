"""Employer, dates and job title -- byte for byte, both links of the chain.

Identity and education are safe by construction: ``CvContent`` has no field
for a name, an email or a degree, so the template cannot render a generated
one. Employer, period and title are the exception. They *are* ``CvEntry``
fields, filled from ``profile.json`` by ``compose.plan`` and copied forward by
``compose.content`` -- convention rather than structure. This module is what
the design names as the mitigation for that gap.

Two links, both checked:

    CvContent entry  ==  SelectionPlan position  ==  profile.json

Checking only the first would pass a plan whose own heading had drifted,
which is not hypothetical: ``compose.plan`` used to read these four fields off
an arbitrary evidence block's front matter, so a CV could print the front
matter's spelling of an employer and a check against the plan alone would
have agreed with it.

Projects are checked against the plan only. A project has no
``Profile.position`` by design -- its name, dates and links exist in evidence
front matter and nowhere else -- so looking one up would fail every CV that
cites a project.
"""

from __future__ import annotations

from lazyapply_core.domain import (
    CvContent,
    CvEntry,
    EvidenceKind,
    PositionPlan,
    Profile,
    SelectionPlan,
    Violation,
    ViolationKind,
)
from lazyapply_core.ingest.slug import slugify


def verify_facts(
    content: CvContent,
    *,
    plan: SelectionPlan,
    profile: Profile,
) -> tuple[Violation, ...]:
    """Check every heading on the page against the plan, and the plan against
    the profile.

    Keyed on the label rather than on an index, because the page's order is
    the renderer's business: a verifier that paired ``content.experience[i]``
    with ``plan.positions[i]`` would report every field of every heading as
    wrong the first time the two were sorted differently.
    """
    by_label = {position.label: position for position in plan.positions}

    violations: list[Violation] = []
    for entry in (*content.experience, *content.projects):
        position = by_label.get(entry.label)
        if position is None:
            violations.append(
                _violation(
                    "",
                    f"the page carries a heading for {entry.label!r}, which the "
                    f"selection plan never chose",
                )
            )
            continue
        violations.extend(_against_plan(entry, position))

    violations.extend(_plan_against_profile(plan, profile))
    return tuple(violations)


def _against_plan(entry: CvEntry, position: PositionPlan) -> list[Violation]:
    """The fields a model could have rewritten on the way through.

    ``label`` is not among them. The entry was looked up *by* its label, so a
    mismatch there is already the "heading the plan never chose" violation
    above; comparing it again would report one tampered employer twice.
    """
    return [
        _violation(
            position.position_id,
            f"{position.position_id}: the page says {field} {written!r}, the plan "
            f"says {expected!r}",
        )
        for field, written, expected in (
            ("period", entry.period, position.period),
            ("title", entry.detail, position.detail),
            ("ai label", entry.ai, position.ai),
        )
        if written != expected
    ]


def _plan_against_profile(plan: SelectionPlan, profile: Profile) -> list[Violation]:
    """The second link: every employment heading exists in profile.json.

    Joined on the slug, not on ``company ==``, because the slug is already the
    key the plan groups by -- an exact string join is a second, stricter
    notion of identity living beside the first, and it fails open. Same
    reasoning, same function, as ``compose.plan._position_for``.
    """
    by_slug = {slugify(position.company): position for position in profile.positions}

    violations: list[Violation] = []
    for position in plan.positions:
        if position.kind is EvidenceKind.PROJECT:
            continue
        verified = by_slug.get(position.position_id)
        if verified is None:
            violations.append(
                _violation(
                    position.position_id,
                    f"{position.position_id}: no position in profile.json matches this heading",
                )
            )
            continue
        violations.extend(
            _violation(
                position.position_id,
                f"{position.position_id}: the plan says {field} {planned!r}, "
                f"profile.json says {expected!r}",
            )
            for field, planned, expected in (
                ("employer", position.label, verified.company),
                ("title", position.detail, verified.title),
            )
            if planned != expected
        )
    return violations


def _violation(position_id: str, detail: str) -> Violation:
    """``position_id`` is empty for a heading the plan never chose.

    There is no position to route it to, which is correct: the bridge builds
    headings from the plan, so an unplanned one is a code failure rather than
    something re-composing a position could repair.
    """
    return Violation(kind=ViolationKind.HARD_FACT, detail=detail, position_id=position_id)
