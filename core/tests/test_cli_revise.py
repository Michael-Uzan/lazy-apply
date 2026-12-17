"""`lazyapply moves` and `lazyapply revise`, end to end on the example data.

Each test makes a CV with the real ``cv`` command and revises it by the key
that command printed, so the key a user copies is the key under test.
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
OFFLINE = ["--fake", "--no-telemetry"]


def where(cache: Path) -> list[str]:
    return ["--data-dir", str(EXAMPLE), "--cache-dir", str(cache)]


@pytest.fixture
def made(tmp_path: Path) -> tuple[Path, str, Path]:
    """(cache dir, plan key, first PDF) for the strong-match example."""
    cache = tmp_path / "cache"
    shutil.copytree(EXAMPLE / "cache/roles", cache / "roles")
    pdf = tmp_path / "first.pdf"
    result = runner.invoke(
        app,
        [
            "cv",
            str(EXAMPLE / "roles/strong-match.txt"),
            *("--top-k", "5", "--out", str(pdf)),
            *OFFLINE,
            *where(cache),
        ],
    )
    assert result.exit_code == 0, result.stdout
    match = re.search(r"plan_key\s+(\w+)", result.stdout)
    assert match, result.stdout

    return cache, match.group(1), pdf


def revise(cache: Path, key: str, *args: str):
    return runner.invoke(app, ["revise", key, *args, *OFFLINE, *where(cache)])


def test_cv_prints_the_key_that_revise_takes(made: tuple[Path, str, Path]) -> None:
    """Catches a `cv` that stores under a key it never shows: the user would
    have nothing to pass to `moves` or `revise`."""
    _, key, _ = made

    assert re.fullmatch(r"[0-9a-f]{16}", key)


def test_moves_lists_targets_in_the_form_revise_reads(made: tuple[Path, str, Path]) -> None:
    """Catches a menu printed in a shape the command line cannot take back."""
    cache, key, _ = made

    result = runner.invoke(app, ["moves", key, *OFFLINE, *where(cache)])

    assert result.exit_code == 0, result.stdout
    assert "summary" in result.stdout
    assert "bullet:northwind-trading:2" in result.stdout
    assert "no evidence for this under" in result.stdout


def test_a_revision_writes_the_new_pdf_and_names_the_version(
    made: tuple[Path, str, Path], tmp_path: Path
) -> None:
    """Catches a revise that stores but writes nothing, or reports the old
    version number."""
    cache, key, first = made
    out = tmp_path / "second.pdf"

    result = revise(
        cache, key, "--target", "bullet:northwind-trading:2", "--move", "shorter", "--out", str(out)
    )

    assert result.exit_code == 0, result.stdout
    assert "version 2" in result.stdout
    assert out.read_bytes().startswith(b"%PDF-")
    assert out.read_bytes() != first.read_bytes()


def test_undo_restores_the_first_pdf_byte_for_byte(
    made: tuple[Path, str, Path], tmp_path: Path
) -> None:
    """Catches `--undo` that re-renders or writes nothing."""
    cache, key, first = made
    scratch = tmp_path / "second.pdf"
    revise(
        cache,
        key,
        "--target",
        "bullet:northwind-trading:2",
        "--move",
        "shorter",
        "--out",
        str(scratch),
    )
    out = tmp_path / "undone.pdf"

    result = revise(cache, key, "--undo", "--out", str(out))

    assert result.exit_code == 0, result.stdout
    assert out.read_bytes() == first.read_bytes()


@pytest.mark.parametrize(
    "args",
    [
        ["--target", "summary", "--move", "drop"],
        ["--target", "project:lazy-apply", "--move", "shorter"],
        ["--target", "bullet:northwind-trading:2", "--move", "emphasize"],
        ["--target", "bullet:northwind-trading:2", "--move", "shorter", "--term", "react"],
        ["--target", "bullet:northwind-trading:2", "--move", "emphasize", "--term", "cobol"],
        ["--target", "nonsense", "--move", "shorter"],
        ["--target", "summary", "--move", "sparkle"],
        ["--move", "shorter"],
        [],
    ],
)
def test_a_refusal_is_one_line_with_no_traceback(
    made: tuple[Path, str, Path], args: list[str]
) -> None:
    """Catches a pydantic or Python error escaping as a traceback. A menu
    mistake and a refused move are both for the user to read, not to debug."""
    cache, key, _ = made

    result = revise(cache, key, *args)

    assert result.exit_code == 1
    assert result.exception is None or isinstance(result.exception, SystemExit)
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    assert len(lines) == 1 and lines[0].startswith("error:"), result.stdout


def test_an_unknown_key_says_to_generate_again(made: tuple[Path, str, Path]) -> None:
    """Catches a crash on a key nothing is stored under."""
    cache, _, _ = made

    result = revise(cache, "0" * 16, "--undo")

    assert result.exit_code == 1
    assert "lazyapply cv" in result.stdout


def test_undo_needs_neither_the_evidence_nor_a_provider(
    made: tuple[Path, str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches undo filling the in-memory store like a command that searches:
    it only moves a pointer, so a half-written evidence block, or no network to
    embed an edited one, must not stand in its way."""
    cache, key, _ = made
    out = str(tmp_path / "x.pdf")
    changed = revise(
        cache, key, "--target", "bullet:northwind-trading:2", "--move", "shorter", "--out", out
    )
    assert changed.exit_code == 0, changed.output
    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)
    with (data / "evidence/northwind.md").open("a") as file:
        file.write("\n## Still writing this one\n")

    def no_network(*_: object) -> None:
        raise AssertionError("undo embedded something")

    monkeypatch.setattr("lazyapply_core.embed.fake.FakeEmbedder.embed_documents", no_network)
    options = ["--data-dir", str(data), "--cache-dir", str(cache), "--out", out]
    result = runner.invoke(app, ["revise", key, "--undo", *OFFLINE, *options])

    assert result.exit_code == 0, result.output
    assert "restored version 1" in result.output
