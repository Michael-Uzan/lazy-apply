"""Two profiles of one person, one posting: nothing of one reaches the other.

Both are called Dana Levi, which is the case that went wrong: the PDF is named
after the person and the folder after the posting, so the second export
replaced the first.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
from click.testing import Result
from typer.testing import CliRunner

from home_fixtures import EXAMPLE, add_profile
from lazyapply_core.cli import app
from lazyapply_core.tui.session import Session

STRONG = str(EXAMPLE / "roles/strong-match.txt")
OFFLINE = ("--fake", "--in-memory", "--no-telemetry")
SHORTER = ("--target", "bullet:northwind-trading:0", "--move", "shorter")


@pytest.fixture
def home(_own_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A home with both profiles and the committed extractions, run from an
    empty working directory: ``revise`` falls back to ``cv.pdf`` there."""
    add_profile(_own_home, "software")
    add_profile(_own_home, "mechanical")
    shutil.copytree(EXAMPLE / "cache/roles", _own_home / ".cache/roles")
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)

    return _own_home


def run(command: str, *args: str, profile: str) -> Result:
    return CliRunner().invoke(app, [command, *args, "--profile", profile, *OFFLINE])


def make_cv(profile: str, *args: str) -> str:
    """Runs ``cv`` on the strong match. Returns the key it printed."""
    result = run("cv", STRONG, "--top-k", "5", *args, profile=profile)
    assert result.exit_code == 0, result.output
    found = re.search(r"plan_key\s+(\w+)", result.output)
    assert found, result.output

    return found.group(1)


def every_file(*folders: Path) -> dict[str, bytes]:
    return {
        str(path): path.read_bytes()
        for folder in folders
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_one_posting_from_two_profiles_gives_two_pdfs(home: Path) -> None:
    """Catches one ``out/`` for everyone: the folder is claimed by posting
    alone, so the second profile's CV replaced the first's."""
    make_cv("software")
    make_cv("mechanical")

    assert len(list((home / "out/software").glob("*/*.pdf"))) == 1
    assert len(list((home / "out/mechanical").glob("*/*.pdf"))) == 1
    assert {path.name for path in (home / "out").iterdir()} == {"software", "mechanical"}


def test_the_tui_and_cv_write_to_the_same_folder(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the TUI resolving the folder its own way: a CV it exported
    would then not be found by ``lazyapply revise``."""
    sessions: list[Session] = []
    monkeypatch.setattr(
        "lazyapply_core.tui.app.LazyApplyApp.run", lambda self: sessions.append(self.session)
    )
    make_cv("software")

    result = run("tui", profile="software")

    assert result.exit_code == 0, result.output
    (folder,) = (home / "out/software").iterdir()
    assert sessions[0].out_dir == folder.parent


def test_an_explicit_out_dir_gets_no_profile_folder(home: Path, tmp_path: Path) -> None:
    """Catches adding the profile to a folder the user spelled out, and
    ``revise`` looking for it somewhere ``cv`` did not put it."""
    chosen = tmp_path / "chosen"

    key = make_cv("software", "--out-dir", str(chosen))

    (pdf,) = chosen.glob("*/*.pdf")
    assert not (home / "out").exists()

    result = run("revise", key, *SHORTER, "--out-dir", str(chosen), profile="software")
    assert result.exit_code == 0, result.output
    assert f"wrote {pdf}" in result.output


def test_revise_finds_the_folder_cv_made(home: Path) -> None:
    """Catches ``revise`` still searching ``out/`` itself: it would find no
    application and drop a ``cv.pdf`` in the working directory."""
    key = make_cv("software")
    (pdf,) = (home / "out/software").glob("*/*.pdf")

    for args in (SHORTER, ("--undo",)):
        result = run("revise", key, *args, profile="software")
        assert result.exit_code == 0, result.output
        assert f"wrote {pdf}" in result.output


@pytest.mark.parametrize(
    ("command", "args"),
    [("moves", ()), ("revise", SHORTER), ("revise", ("--undo",))],
    ids=["moves", "revise", "undo"],
)
def test_a_key_from_another_profile_changes_nothing(
    command: str, args: tuple[str, ...], home: Path
) -> None:
    """Catches relying on the evidence check: two profiles that share their
    evidence pass it, and ``--undo`` never ran it at all."""
    key = make_cv("software")
    revised = run("revise", key, *SHORTER, profile="software")
    assert revised.exit_code == 0, revised.output
    watched = (home / ".cache/cvs", home / "out", Path.cwd())
    before = every_file(*watched)
    assert before

    result = run(command, key, *args, profile="mechanical")

    assert result.exit_code == 1, result.output
    assert "this CV belongs to profile 'software', not 'mechanical'" in result.output
    assert every_file(*watched) == before


def test_a_cv_stored_before_profiles_were_recorded_is_not_checked(home: Path) -> None:
    """Catches refusing a manifest with no ``profile_id``: every CV the owner
    already has would have to be composed, and paid for, again."""
    key = make_cv("software")
    (manifest,) = (home / ".cache/cvs" / key).rglob("manifest.json")
    stored = json.loads(manifest.read_text())
    assert stored.pop("profile_id") == "software"
    manifest.write_text(json.dumps(stored))

    result = run("moves", key, profile="software")

    assert result.exit_code == 0, result.output


def test_an_unwritable_home_stops_cv_before_it_composes(home: Path, tmp_path: Path) -> None:
    """Catches resolving the output folder after the CV is made: with the
    cache elsewhere, the model would be paid for before the refusal."""
    cache = tmp_path / "cache"
    shutil.copytree(EXAMPLE / "cache/roles", cache / "roles")
    home.chmod(0o500)
    try:
        result = run("cv", STRONG, "--top-k", "5", "--cache-dir", str(cache), profile="software")
    finally:
        home.chmod(0o700)

    assert result.exit_code == 1
    assert result.output == f"error: cannot write to {home}\n"
    assert not (cache / "cvs").exists()
