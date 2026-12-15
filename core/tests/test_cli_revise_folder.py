"""`lazyapply revise` rewriting the application folder its CV was made in.

Each test makes the CV with ``cv --out-dir`` and revises it by the printed key,
so the lookup that is under test is the one a user's run would take.
"""

import re
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from lazyapply_core.cli import app
from lazyapply_core.config import REPO_ROOT

runner = CliRunner()
EXAMPLE = REPO_ROOT / "data/example"
OFFLINE = ["--fake", "--in-memory", "--no-telemetry"]
SHORTER = ["--target", "bullet:northwind-trading:2", "--move", "shorter"]


def where(cache: Path) -> list[str]:
    return ["--data-dir", str(EXAMPLE), "--cache-dir", str(cache)]


def make_cv(cache: Path, *args: str) -> str:
    result = runner.invoke(
        app,
        [
            "cv",
            str(EXAMPLE / "roles/strong-match.txt"),
            *("--top-k", "5"),
            *OFFLINE,
            *where(cache),
            *args,
        ],
    )
    assert result.exit_code == 0, result.stdout
    match = re.search(r"plan_key\s+(\w+)", result.stdout)
    assert match, result.stdout

    return match.group(1)


@pytest.fixture
def made(tmp_path: Path) -> tuple[Path, Path, str]:
    """(cache dir, out dir, plan key) for a CV made into a folder."""
    cache = tmp_path / "cache"
    shutil.copytree(EXAMPLE / "cache/roles", cache / "roles")
    out = tmp_path / "out"

    return cache, out, make_cv(cache, "--out-dir", str(out))


def pdf_in(out: Path) -> Path:
    return next(out.iterdir()) / "Dana Levi.pdf"


def test_a_revision_rewrites_the_pdf_in_its_application_folder(
    made: tuple[Path, Path, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a revise that still writes ``cv.pdf`` beside the shell: the
    folder would keep the old CV under the name the user uploads."""
    cache, out, key = made
    before = pdf_in(out).read_bytes()
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(
        app, ["revise", key, *SHORTER, "--out-dir", str(out), *OFFLINE, *where(cache)]
    )

    assert result.exit_code == 0, result.stdout
    assert pdf_in(out).read_bytes() != before
    assert not (tmp_path / "cv.pdf").exists()


def test_undo_restores_the_pdf_in_its_application_folder(
    made: tuple[Path, Path, str],
) -> None:
    """Catches an ``--undo`` that restores the version but writes it
    somewhere else, so the folder is left holding the revision."""
    cache, out, key = made
    before = pdf_in(out).read_bytes()
    tail = ["--out-dir", str(out), *OFFLINE, *where(cache)]
    runner.invoke(app, ["revise", key, *SHORTER, *tail])

    result = runner.invoke(app, ["revise", key, "--undo", *tail])

    assert result.exit_code == 0, result.stdout
    assert pdf_in(out).read_bytes() == before


def test_a_cv_with_no_folder_still_writes_cv_pdf(tmp_path: Path, monkeypatch) -> None:
    """Catches a lookup that fails when nothing matches: a CV made with an
    explicit ``--out`` has no folder, and revising it must work as before."""
    cache = tmp_path / "cache"
    shutil.copytree(EXAMPLE / "cache/roles", cache / "roles")
    key = make_cv(cache, "--out", str(tmp_path / "first.pdf"))
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)

    result = runner.invoke(
        app,
        ["revise", key, *SHORTER, "--out-dir", str(tmp_path / "out"), *OFFLINE, *where(cache)],
    )

    assert result.exit_code == 0, result.stdout
    assert (workdir / "cv.pdf").read_bytes().startswith(b"%PDF-")


def test_a_damaged_neighbour_folder_does_not_stop_the_revision(
    made: tuple[Path, Path, str],
) -> None:
    """Catches a lookup that dies on one unreadable ``role.json``, which
    would make every CV in ``out/`` unrevisable."""
    cache, out, key = made
    (out / "aaa-broken").mkdir()
    (out / "aaa-broken" / "role.json").write_text("{not json")
    before = pdf_in(out).read_bytes()

    result = runner.invoke(
        app, ["revise", key, *SHORTER, "--out-dir", str(out), *OFFLINE, *where(cache)]
    )

    assert result.exit_code == 0, result.stdout
    assert pdf_in(out).read_bytes() != before
