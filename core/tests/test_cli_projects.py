"""The project fill through the real commands, offline, on fictional projects.

``data/example`` carries one project and the posting matches it, so nothing is
left over to rank or fill. These tests copy it and add three, which is the
situation the feature exists for: a profile with more projects than the
posting asked about.
"""

import shutil
from pathlib import Path

from typer.testing import CliRunner

from lazyapply_core.cli import app
from lazyapply_core.config import REPO_ROOT

runner = CliRunner()
EXAMPLE = REPO_ROOT / "data/example"

_PROJECT = """\
---
kind: project
name: {name}
links:
  Code: https://github.com/example/{slug}
---

## {name} first block
tags: [python]

Built {name} as a small tool.

## {name} second block
tags: [python]

Wrote tests for {name}.
"""


def _data_with_projects(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)
    for name in ("Vector Search CLI", "Budget App", "Chess Clock"):
        slug = name.lower().replace(" ", "-")
        (data / "evidence" / f"{slug}.md").write_text(_PROJECT.format(name=name, slug=slug))
    return data


# 8 rather than the example's 5: the fake embedder's ranking is noise and the
# three added projects add six blocks competing for each requirement's top
# slots, so 5 lands this posting BORDERLINE for a reason unrelated to the fill.
def _args(command: str, data: Path, cache: Path, *extra: str) -> list[str]:
    return [
        command,
        str(EXAMPLE / "roles/strong-match.txt"),
        *extra,
        "--data-dir",
        str(data),
        "--cache-dir",
        str(cache),
        "--top-k",
        "8",
        "--fake",
        "--in-memory",
        "--no-telemetry",
    ]


def test_plan_shows_the_project_ranking(seeded_cache: Path, tmp_path: Path) -> None:
    """Catches a plan command that hides the ranking: the fill and the link
    line follow it, so a user comparing two postings could not see why their
    plan keys differ."""
    data = _data_with_projects(tmp_path)

    result = runner.invoke(app, _args("plan", data, seeded_cache))

    assert result.exit_code == 0, result.stdout
    assert "projects ranked" in result.stdout
    assert "vector-search-cli" in result.stdout


def test_cv_fills_the_page_with_the_unmatched_projects(seeded_cache: Path, tmp_path: Path) -> None:
    """Catches a command that never passes the ranker and cache through: the
    CV would be the one the posting matched, with the spare room left empty."""
    data = _data_with_projects(tmp_path)
    out = tmp_path / "cv.pdf"

    result = runner.invoke(app, _args("cv", data, seeded_cache, "--out", str(out)))

    assert result.exit_code == 0, result.stdout
    assert "1 page" in result.stdout
    html = next((seeded_cache / "cvs").rglob("*.html")).read_text()
    assert all(name in html for name in ("Vector Search CLI", "Budget App", "Chess Clock"))


def test_the_ranking_is_cached_under_the_cache_dir(seeded_cache: Path, tmp_path: Path) -> None:
    """Catches a ranking cache that ignores ``--cache-dir``: it would write
    into the repository's own cache during a test run."""
    data = _data_with_projects(tmp_path)

    runner.invoke(app, _args("plan", data, seeded_cache))

    assert list((seeded_cache / "project-ranks").glob("*.json"))
