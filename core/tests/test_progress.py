"""The progress callback: which stages a fit check and a CV report, in order."""

from __future__ import annotations

from pathlib import Path

from conftest import NOW
from lazyapply_core.config import load_settings
from lazyapply_core.domain import Stage
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.service import FitCheck, check_fit, generate_cv
from service_fixtures import EXAMPLE, fit_for


def _check(cache: Path, seen: list[Stage]) -> FitCheck:
    _, deps, _ = fit_for(EXAMPLE, cache, "strong-match.txt")
    settings = load_settings(EXAMPLE, cache)

    return check_fit(
        (EXAMPLE / "roles" / "strong-match.txt").read_text(),
        profile=load_profile(settings.profile_path),
        evidence={ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)},
        deps=deps,
        top_k=5,
        progress=seen.append,
    )


def _collapsed(stages: list[Stage]) -> list[Stage]:
    """Consecutive repeats folded: the graph loops, the order is what counts."""
    folded: list[Stage] = []
    for stage in stages:
        if not folded or folded[-1] is not stage:
            folded.append(stage)

    return folded


def test_a_fit_check_reports_its_three_stages(seeded_cache: Path) -> None:
    """Catches a stage emitted after the work it names (the dashboard would
    say "judging" once judging is over), or one stage forgotten."""
    seen: list[Stage] = []
    _check(seeded_cache, seen)

    assert seen == [Stage.EXTRACTING, Stage.RETRIEVING, Stage.JUDGING]


def test_a_new_cv_reports_writing_before_fitting_before_saving(seeded_cache: Path) -> None:
    """Catches the callback not reaching the graph, or a node announced
    under the wrong stage: the order is what the dashboard shows."""
    _, deps, _ = fit_for(EXAMPLE, seeded_cache, "strong-match.txt")
    check = _check(seeded_cache, [])
    seen: list[Stage] = []
    generate_cv(check, deps=deps, now=NOW, progress=seen.append)

    order = [Stage.PLANNING, Stage.WRITING, Stage.VERIFYING, Stage.FITTING, Stage.SAVING]
    firsts = [_collapsed(seen).index(stage) for stage in order]
    assert firsts == sorted(firsts)
    assert _collapsed(seen)[-1] is Stage.SAVING


def test_a_reused_cv_reports_no_writing(seeded_cache: Path) -> None:
    """Catches a callback the reuse path still drives through the graph:
    a stored CV makes no model call, so "writing bullets" would be a lie."""
    _, deps, _ = fit_for(EXAMPLE, seeded_cache, "strong-match.txt")
    check = _check(seeded_cache, [])
    generate_cv(check, deps=deps, now=NOW)
    seen: list[Stage] = []
    result = generate_cv(check, deps=deps, now=NOW, progress=seen.append)

    assert result.reused is True
    assert Stage.WRITING not in seen


def test_progress_defaults_to_nothing(seeded_cache: Path) -> None:
    """Catches a required ``progress`` parameter, which would break every
    CLI caller that has no use for one."""
    check, deps, _ = fit_for(EXAMPLE, seeded_cache, "strong-match.txt")

    assert generate_cv(check, deps=deps, now=NOW).plan_key
