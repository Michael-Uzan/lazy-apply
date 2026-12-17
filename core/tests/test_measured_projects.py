"""The measurement behind ``MIN_PROJECTS_CEILING``, held by a test."""

from __future__ import annotations

from typing import Any

import pytest

from conftest import NOW, with_jobs
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.pipeline import plan_for, with_projects
from lazyapply_core.compose.render.loop import render_to_fit
from lazyapply_core.compose.verify.content import must_haves_by_line
from lazyapply_core.config import MAX_POSITIONS, MIN_PROJECTS_CEILING, CvLimits
from lazyapply_core.domain import EvidenceKind
from lazyapply_core.ingest.parser import parse_evidence

_LONG_LINE = (
    "Implemented fault-tolerant {name} synchronisation across distributed storage, "
    "reconciling conflicting revisions and preserving uninterrupted collaboration "
    "for dispersed teams"
)
"""As long as a project line may be: one word more and it wraps to a third line,
over its budget. Under 18 words, so the fake composer quotes all of it."""


def _project(name: str) -> tuple[Any, ...]:
    head = f"---\nkind: project\nname: {name}\nlinks:\n  Code: https://example.com/{name}\n---\n\n"
    blocks = "".join(
        f"## {name} {part}\ntags: [python]\n\n{_LONG_LINE.format(name=name)}.\n\n"
        for part in ("storage", "interface")
    )

    return parse_evidence(head + blocks, source_file=f"evidence/{name}.md")


@pytest.mark.parametrize("posting", ["fit_fixtures_strong", "fit_fixtures_weak"])
def test_three_projects_still_fit_a_seven_job_cv(
    posting: str, request: pytest.FixtureRequest
) -> None:
    """Catches raising the ceiling, or a layout change that lowers what fits.
    The settings screen accepts up to this many, and a value it accepts must
    not stop CVs from being made. Measured on these lines: 3 takes up to two
    trims, 4 takes four and shows two projects, and 5 runs to two pages."""
    jobs = [(f"Firm {i}", f"{2020 - i}-01", f"{2021 - i}-06") for i in range(5)]
    fixtures = with_jobs(request.getfixturevalue(posting), jobs)
    blocks = [block for name in ("alpha", "beta", "gamma", "delta") for block in _project(name)]
    evidence = {block.evidence_id: block for block in (*fixtures["evidence"], *blocks)}
    role, profile, composer = fixtures["role"], fixtures["profile"], FakeComposer()
    limits = CvLimits(min_projects=MIN_PROJECTS_CEILING)

    plan = with_projects(
        plan_for(
            report=fixtures["report"],
            role=role,
            profile=profile,
            evidence=evidence,
            now=NOW,
            limits=limits,
        ),
        role=role,
        profile=profile,
        evidence=evidence,
        composer=composer,
        limits=limits,
    )
    bullets = {
        position.position_id: composer.write_position(
            position, evidence=evidence, profile=profile, role=role
        )
        for position in plan.positions
    }
    written = tuple(bullet for position in bullets.values() for bullet in position.bullets)
    summary = composer.write_summary(written, role=role, profile=profile).text
    content = build_content(plan, bullets=bullets, summary=summary)
    fit = render_to_fit(profile, content, covers=must_haves_by_line(bullets, plan=plan, role=role))

    planned = [position for position in plan.positions if position.kind is EvidenceKind.PROJECT]
    assert len(planned) == MIN_PROJECTS_CEILING
    assert fit.violations == ()
    assert fit.rendered.page_count == 1
    assert len(fit.content.experience) == MAX_POSITIONS
