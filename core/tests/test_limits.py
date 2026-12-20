"""The four CV limits, from settings through to the plan, the key and the page.

``test_compose_cutoff.py`` and ``test_compose_floor.py`` test the rules with the
numbers passed in. These test that a number set by the user gets there.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from conftest import NOW
from lazyapply_core.cli import app
from lazyapply_core.cli.cv import _cut_reason
from lazyapply_core.config import CvLimits, load_settings
from lazyapply_core.domain import CutReason, EvidenceKind, SelectionPlan, Verdict
from lazyapply_core.service import build_deps, generate_cv, plan_cv
from lazyapply_core.telemetry import Run
from service_fixtures import EXAMPLE, data_with_projects, fit_for


def labels(plan: SelectionPlan, kind: EvidenceKind) -> list[str]:
    return [position.label for position in plan.positions if position.kind is kind]


def test_deps_carry_the_limits_from_settings(tmp_path: Path) -> None:
    """Catches ``build_deps`` leaving the limits at their defaults: every
    other test here sets them on ``Deps`` directly and would still pass."""
    settings = load_settings(EXAMPLE, tmp_path, saved={"max_positions": 3})

    assert build_deps(settings, fake=True, run=Run.off()).limits == CvLimits(max_positions=3)


def test_max_jobs_cuts_the_cv(seeded_cache: Path) -> None:
    """Catches a limit that stops at ``Deps``: accepted, and no effect."""
    check, deps, _ = fit_for(EXAMPLE, seeded_cache, "strong-match.txt")
    deps = dataclasses.replace(deps, limits=CvLimits(max_positions=1))

    selection = plan_cv(check, deps=deps, now=NOW, model_id="m").selection

    assert labels(selection, EvidenceKind.EMPLOYMENT) == ["Northwind Trading"]
    assert [(cut.label, cut.reason) for cut in selection.cut] == [
        ("Orchid Labs", CutReason.TOO_MANY)
    ]


def test_plan_and_cv_agree_on_the_key(seeded_cache: Path) -> None:
    """Catches a limit read by one of the two: ``plan`` would print a key no
    stored CV answers to."""
    check, deps, _ = fit_for(EXAMPLE, seeded_cache, "strong-match.txt")
    model_id = deps.composer.model_id
    default = plan_cv(check, deps=deps, now=NOW, model_id=model_id).plan_key
    deps = dataclasses.replace(deps, limits=CvLimits(max_positions=1, min_projects=0))

    planned = plan_cv(check, deps=deps, now=NOW, model_id=model_id).plan_key

    assert generate_cv(check, deps=deps, now=NOW).plan_key == planned
    assert planned != default


def test_a_limit_that_cuts_nothing_reuses_the_cv(seeded_cache: Path) -> None:
    """Catches the limits folded into the key: changing one would pay to
    write the same CV again."""
    check, deps, composer = fit_for(EXAMPLE, seeded_cache, "strong-match.txt")
    generate_cv(check, deps=deps, now=NOW)
    written = composer.writes
    deps = dataclasses.replace(deps, limits=CvLimits(max_years_back=49))

    again = generate_cv(check, deps=deps, now=NOW)

    assert again.reused is True
    assert composer.writes == written


def test_years_back_reaches_the_plan(seeded_cache: Path, career: Any) -> None:
    """Catches two limits swapped or one left at its default."""
    check, deps, _ = fit_for(EXAMPLE, seeded_cache, "bad-match.txt")
    older = career([("Old Harbor", "2010-01", "2014-12")])
    check = dataclasses.replace(
        check,
        role=older["role"],
        report=older["report"],
        profile=older["profile"],
        evidence={block.evidence_id: block for block in older["evidence"]},
    )

    def cut(years: int) -> list[tuple[str, CutReason]]:
        limited = dataclasses.replace(deps, limits=CvLimits(max_years_back=years))
        selection = plan_cv(check, deps=limited, now=NOW, model_id="m").selection

        return [(job.label, job.reason) for job in selection.cut]

    assert cut(10) == [("Old Harbor", CutReason.TOO_OLD)]
    assert cut(15) == []


def test_min_projects_reaches_the_plan(seeded_cache: Path, tmp_path: Path) -> None:
    """Catches the floor left at two. Zero is the case a ``or`` would turn
    back into the default."""
    data = data_with_projects(tmp_path)
    check, deps, _ = fit_for(data, seeded_cache, "strong-match.txt", top_k=8)
    assert check.report.verdict is Verdict.GENERATE

    def projects(minimum: int) -> list[str]:
        limited = dataclasses.replace(deps, limits=CvLimits(min_projects=minimum))
        selection = plan_cv(check, deps=limited, now=NOW, model_id="m").selection

        return labels(selection, EvidenceKind.PROJECT)

    matched = projects(0)
    assert len(matched) < 3
    assert len(projects(3)) == 3
    assert projects(3)[: len(matched)] == matched


def test_the_plan_command_says_the_number_in_use(_own_home: Path, seeded_cache: Path) -> None:
    """Catches the reason built from the default: "beyond the newest 7 jobs"
    about a career of two."""
    _own_home.mkdir()
    (_own_home / "settings.json").write_text('{"max_positions": 1}')
    args = ["plan", str(EXAMPLE / "roles/strong-match.txt"), "--data-dir", str(EXAMPLE)]

    result = CliRunner().invoke(app, [*args, "--cache-dir", str(seeded_cache), "--fake"])

    assert result.exit_code == 0, result.output
    assert "cut   Orchid Labs" in result.output
    assert "beyond the newest job\n" in result.output


@pytest.mark.parametrize(
    ("reason", "limits", "text"),
    [
        (CutReason.TOO_MANY, CvLimits(max_positions=2), "beyond the newest 2 jobs"),
        (CutReason.TOO_MANY, CvLimits(max_positions=1), "beyond the newest job"),
        (CutReason.TOO_OLD, CvLimits(max_years_back=10), "ended over 10 years ago"),
        (CutReason.TOO_OLD, CvLimits(max_years_back=1), "ended over a year ago"),
    ],
)
def test_a_cut_is_explained_in_plain_words(reason: CutReason, limits: CvLimits, text: str) -> None:
    """Catches "the newest 1 jobs" and "1 years"."""
    assert _cut_reason(reason, limits) == text
