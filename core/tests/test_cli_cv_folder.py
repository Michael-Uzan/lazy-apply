"""`lazyapply cv` writing one folder per application, end to end on the example.

Both cached example roles name a company, so the no-company fallback is
covered where it can be built directly, in ``test_application_naming.py``.
Every test passes ``--out-dir``: none may write to the real ``out/``.
"""

import json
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


@pytest.fixture
def cache(tmp_path: Path) -> Path:
    cache = tmp_path / "cache"
    shutil.copytree(EXAMPLE / "cache/roles", cache / "roles")

    return cache


def cv(cache: Path, role: str, *args: str):
    return runner.invoke(
        app,
        [
            "cv",
            str(EXAMPLE / "roles" / role),
            *("--top-k", "5"),
            *OFFLINE,
            *("--data-dir", str(EXAMPLE), "--cache-dir", str(cache)),
            *args,
        ],
    )


def only_folder(out: Path) -> Path:
    folders = [path for path in out.iterdir() if path.is_dir()]
    assert len(folders) == 1, folders

    return folders[0]


def test_cv_writes_the_pdf_the_posting_and_the_record(tmp_path: Path, cache: Path) -> None:
    """Catches a command that still writes ``cv.pdf``, or one that writes the
    PDF but drops the posting and record -- the two files that say, a month
    on, which role this CV was for."""
    out = tmp_path / "out"

    result = cv(cache, "strong-match.txt", "--out-dir", str(out))

    assert result.exit_code == 0, result.stdout
    folder = only_folder(out)
    assert (folder / "Dana Levi.pdf").read_bytes().startswith(b"%PDF-")
    assert (folder / "posting.txt").read_text() == (EXAMPLE / "roles/strong-match.txt").read_text()
    record = json.loads((folder / "role.json").read_text())
    key = re.search(r"plan_key\s+(\w+)", result.stdout)
    assert key and record["plan_key"] == key.group(1)
    assert record["verdict"] == "generate"
    assert record["posting_file"] == "strong-match.txt"
    assert str(folder / "Dana Levi.pdf") in result.stdout


def test_running_the_same_posting_twice_leaves_one_folder(tmp_path: Path, cache: Path) -> None:
    """Catches a re-run that suffixes ``-2``: the second run is the same
    application, not a new one."""
    out = tmp_path / "out"

    cv(cache, "strong-match.txt", "--out-dir", str(out))
    second = cv(cache, "strong-match.txt", "--out-dir", str(out))

    assert second.exit_code == 0, second.stdout
    only_folder(out)


def test_a_reused_cv_still_writes_its_folder(tmp_path: Path, cache: Path) -> None:
    """Catches writing the folder only on a fresh compose: a CV served from
    the store is the common case, and the folder is what the user came for."""
    first = cv(cache, "strong-match.txt", "--out-dir", str(tmp_path / "first"))
    assert first.exit_code == 0, first.stdout

    second = cv(cache, "strong-match.txt", "--out-dir", str(tmp_path / "second"))

    assert "reused" in second.stdout
    assert (only_folder(tmp_path / "second") / "Dana Levi.pdf").is_file()


def test_an_explicit_out_keeps_the_old_behaviour(tmp_path: Path, cache: Path) -> None:
    """Catches a folder written alongside an explicit ``--out``: the flag
    means "this file", and nothing else may appear."""
    pdf = tmp_path / "mine.pdf"
    out = tmp_path / "out"

    result = cv(cache, "strong-match.txt", "--out", str(pdf), "--out-dir", str(out))

    assert result.exit_code == 0, result.stdout
    assert pdf.read_bytes().startswith(b"%PDF-")
    assert not out.exists()


def test_a_posting_that_is_not_a_fit_makes_no_folder(tmp_path: Path, cache: Path) -> None:
    """Catches claiming the folder before the verdict is known: a SKIP
    would leave an empty folder that looks like an application."""
    out = tmp_path / "out"

    result = cv(cache, "bad-match.txt", "--out-dir", str(out))

    assert result.exit_code == 1
    assert not out.exists()


def test_a_rerun_keeps_the_original_created_date(tmp_path: Path, cache: Path) -> None:
    """Catches a re-run that restamps ``created``: the date is when the
    application was first made, which is the thing worth remembering."""
    out = tmp_path / "out"
    cv(cache, "strong-match.txt", "--out-dir", str(out))
    record_file = only_folder(out) / "role.json"
    record = json.loads(record_file.read_text())
    record["created"] = "2020-01-01"
    record_file.write_text(json.dumps(record))

    cv(cache, "strong-match.txt", "--out-dir", str(out))

    assert json.loads(record_file.read_text())["created"] == "2020-01-01"
