"""`plan_cv`: the plan and key `lazyapply plan` printed, as a function."""

import dataclasses
import json
import shutil
from pathlib import Path

import pytest

from lazyapply_core.cli._shared import current_month
from lazyapply_core.compose.keys import plan_key
from lazyapply_core.compose.pipeline import plan_for, with_projects
from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.domain import Verdict
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.service import Deps, FitCheck, build_deps, check_fit, plan_cv
from lazyapply_core.telemetry import Run

EXAMPLE = REPO_ROOT / "data/example"


class _CountingComposer:
    """Delegates to the real fake and counts every model-shaped call."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self.calls = 0

    @property
    def model_id(self) -> str:
        return self._inner.model_id

    def pick_title(self, *args, **kwargs):
        self.calls += 1
        return self._inner.pick_title(*args, **kwargs)

    def rank_projects(self, *args, **kwargs):
        self.calls += 1
        return self._inner.rank_projects(*args, **kwargs)

    def write_position(self, *args, **kwargs):
        self.calls += 1
        return self._inner.write_position(*args, **kwargs)


def _fit(data_dir: Path, cache: Path, role: str) -> tuple[FitCheck, Deps, _CountingComposer]:
    settings = load_settings(data_dir, cache)
    deps = build_deps(settings, fake=True, in_memory=True, run=Run.off())
    counting = _CountingComposer(deps.composer)
    deps = dataclasses.replace(deps, composer=counting)
    evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
    check = check_fit(
        (EXAMPLE / "roles" / role).read_text(),
        profile=load_profile(settings.profile_path),
        evidence=evidence,
        deps=deps,
        top_k=5,
    )
    return check, deps, counting


def test_plan_cv_key_equals_the_key_of_the_plan_generate_composes_against(
    seeded_cache: Path,
) -> None:
    """Catches a plan that skips ``with_projects`` and so returns a key no CV
    is stored under. Recomputed by hand from the same pieces ``compose_cv``
    uses, not by a second call to ``plan_cv``."""
    check, deps, _ = _fit(EXAMPLE, seeded_cache, "strong-match.txt")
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
        ),
        role=check.role,
        profile=check.profile,
        evidence=check.evidence,
        composer=deps.composer,
        ranks=deps.ranks,
    )
    assert result.plan_key == plan_key(by_hand, by_id=check.evidence, model_id="m")


def test_plan_cv_on_a_refused_posting_makes_no_model_call(seeded_cache: Path) -> None:
    """Catches a title or ranking call made before the verdict gate, which
    would spend money on a posting the system has already said no to."""
    check, deps, counting = _fit(EXAMPLE, seeded_cache, "bad-match.txt")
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
    check, deps, _ = _fit(data, seeded_cache, "strong-match.txt")

    with pytest.raises(ValueError, match="northwind-trading"):
        plan_cv(check, deps=deps, now=current_month(), model_id="m")
