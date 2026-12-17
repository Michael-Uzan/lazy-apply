"""`plan_cv`: the plan and key `lazyapply plan` printed, as a function."""

import json
import shutil
from pathlib import Path

import pytest

from lazyapply_core.cli._shared import current_month
from lazyapply_core.compose.keys import plan_key
from lazyapply_core.compose.pipeline import plan_for, with_projects
from lazyapply_core.domain import Verdict
from lazyapply_core.service import plan_cv
from service_fixtures import EXAMPLE, fit_for


def test_plan_cv_key_equals_the_key_of_the_plan_generate_composes_against(
    seeded_cache: Path,
) -> None:
    """Catches a plan that skips ``with_projects`` and so returns a key no CV
    is stored under. Recomputed by hand from the same pieces ``compose_cv``
    uses, not by a second call to ``plan_cv``."""
    check, deps, _ = fit_for(EXAMPLE, seeded_cache, "strong-match.txt")
    assert check.report.verdict is Verdict.GENERATE

    result = plan_cv(check, deps=deps, now=current_month(), model_id="m")

    from lazyapply_core.compose.experience import opening_for

    opening = opening_for(check.role, check.profile, composer=deps.composer, cache=deps.titles)
    by_hand = with_projects(
        plan_for(
            report=check.report,
            role=check.role,
            profile=check.profile,
            evidence=check.evidence,
            now=current_month(),
            opening=opening,
            limits=deps.limits,
        ),
        role=check.role,
        profile=check.profile,
        evidence=check.evidence,
        composer=deps.composer,
        ranks=deps.ranks,
        limits=deps.limits,
    )
    assert result.plan_key == plan_key(by_hand, by_id=check.evidence, model_id="m")


def test_plan_cv_on_a_refused_posting_makes_no_model_call(seeded_cache: Path) -> None:
    """Catches a title or ranking call made before the verdict gate, which
    would spend money on a posting the system has already said no to."""
    check, deps, counting = fit_for(EXAMPLE, seeded_cache, "bad-match.txt")
    assert check.report.verdict is not Verdict.GENERATE

    result = plan_cv(check, deps=deps, now=current_month(), model_id="m")

    assert counting.calls == 0
    assert result.selection.summary_opening == ""


def test_plan_cv_raises_value_error_for_an_employer_missing_from_the_profile(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a plan that swallows or defers the unknown-employer refusal.
    The CLI turns this ``ValueError`` into one line, so it must arrive as one."""
    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)
    profile = json.loads((data / "profile.json").read_text())
    profile["positions"][0]["company"] = "Northwind Holdings"
    (data / "profile.json").write_text(json.dumps(profile))
    check, deps, _ = fit_for(data, seeded_cache, "strong-match.txt")

    with pytest.raises(ValueError, match="northwind-trading"):
        plan_cv(check, deps=deps, now=current_month(), model_id="m")
