"""`check_fit`: the pipeline `lazyapply fit` ran, as a function."""

from pathlib import Path

from typer.testing import CliRunner

from lazyapply_core.cli import app
from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.domain import FitReport
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.service import build_deps, check_fit
from lazyapply_core.telemetry import Run

EXAMPLE = REPO_ROOT / "data/example"
STRONG = EXAMPLE / "roles/strong-match.txt"


def _check(tmp_path: Path):
    settings = load_settings(EXAMPLE, tmp_path)
    deps = build_deps(settings, fake=True, in_memory=True, run=Run.off())
    evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
    return check_fit(
        STRONG.read_text(),
        profile=load_profile(settings.profile_path),
        evidence=evidence,
        deps=deps,
        top_k=3,
    )


def test_check_fit_matches_the_report_the_fit_command_writes(tmp_path: Path) -> None:
    """Catches a service that re-derives the verdict differently from the
    command it replaced: same posting, same fakes, same report. Only
    ``created_at`` is excluded, because it is the clock."""
    out = tmp_path / "report.json"
    result = CliRunner().invoke(
        app,
        [
            "fit",
            str(STRONG),
            "--data-dir",
            str(EXAMPLE),
            "--cache-dir",
            str(tmp_path / "c"),
            "--fake",
            "--in-memory",
            "--json-out",
            str(out),
        ],
    )
    assert result.exit_code == 0, result.output

    check = _check(tmp_path / "svc")

    written = FitReport.model_validate_json(out.read_text())

    assert check.report.model_dump(exclude={"created_at"}) == written.model_dump(
        exclude={"created_at"}
    )


def test_check_fit_cites_only_the_given_profiles_evidence(tmp_path: Path) -> None:
    """Catches a ``profile_id`` dropped in the move: slice 1's isolation
    crossing a new seam. Every cited id must be one of this profile's blocks."""
    check = _check(tmp_path)

    cited = {eid for match in check.report.matches for eid in match.evidence_ids}

    assert cited
    assert cited <= set(check.evidence)
