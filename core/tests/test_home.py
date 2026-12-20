"""Where the home folder is, what hangs off it, and who may read it."""

from __future__ import annotations

import re
import stat
from pathlib import Path

import pytest
from typer.testing import CliRunner

from lazyapply_core.cli import app
from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.home import (
    HomeError,
    env_file,
    home_dir,
    prepare_private,
    require_writable,
    shown,
)

EXAMPLE = str(REPO_ROOT / "data/example")


def test_home_defaults_to_lazyapply_in_the_users_home(monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a default derived from the module's location, which installed
    is uv's tool folder, where an upgrade may delete it."""
    monkeypatch.delenv("LAZYAPPLY_HOME")

    assert home_dir() == Path.home() / "LazyApply"


@pytest.mark.parametrize("blank", ["", "  "])
def test_a_blank_variable_means_the_default(blank: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches ``Path("")``, which is the working directory: a blank line in a
    shell profile would scatter contact details wherever a command ran."""
    monkeypatch.setenv("LAZYAPPLY_HOME", blank)

    assert home_dir() == Path.home() / "LazyApply"


def test_a_tilde_is_expanded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a folder literally named ``~``: a shell does not expand a
    tilde inside quotes, so the variable arrives with it."""
    monkeypatch.setenv("LAZYAPPLY_HOME", "~/elsewhere")

    assert home_dir() == Path.home() / "elsewhere"


def test_a_relative_home_is_made_absolute(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a path stored relative in ``job.json``, which would point
    somewhere else once a command runs from another folder."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LAZYAPPLY_HOME", "here")

    assert home_dir() == Path.cwd() / "here"


def test_every_default_path_hangs_off_home(_own_home: Path) -> None:
    """Catches one path left on the repo, or on the working directory, which
    would scatter ``out/`` wherever the command happened to run."""
    settings = load_settings()

    assert settings.cache_dir == _own_home / ".cache"
    assert settings.jobs_dir == _own_home / "jobs"
    assert settings.out_dir == _own_home / "out"
    assert settings.data_dir == _own_home / "profiles"


def test_settings_read_the_env_file_in_home(
    _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches an ``env_file`` fixed when the class was defined, which would
    ignore ``LAZYAPPLY_HOME`` and read another home's key."""
    _own_home.mkdir()
    env_file().write_text("VOYAGE_API_KEY=from-home\n")
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)

    assert load_settings().voyage_api_key == "from-home"


def test_shown_writes_the_users_home_as_a_tilde() -> None:
    """Catches a message that prints the account name, and one that mangles a
    path outside the user's home."""
    assert shown(Path.home() / "LazyApply/.env") == "~/LazyApply/.env"
    assert shown(Path("/srv/lazy")) == "/srv/lazy"


def test_a_prepared_home_is_private(_own_home: Path) -> None:
    """Catches a plain ``mkdir``, which leaves contact details and a key
    readable by every account on the machine."""
    prepare_private(_own_home / "out")

    assert stat.S_IMODE(_own_home.stat().st_mode) == 0o700


def test_preparing_a_path_outside_home_creates_nothing(tmp_path: Path, _own_home: Path) -> None:
    """Catches creating the home on every run: a developer who passes both
    directories would get a folder they never asked for."""
    prepare_private(tmp_path / "cache")

    assert not _own_home.exists()


@pytest.mark.parametrize("broken", ["a file", "read-only"])
def test_a_home_that_cannot_be_written_is_one_sentence(broken: str, _own_home: Path) -> None:
    """Catches the ``FileExistsError`` or ``PermissionError`` that would reach
    the user as a traceback, from whichever cache happened to write first."""
    if broken == "a file":
        _own_home.write_text("")
    else:
        _own_home.mkdir(mode=0o500)

    try:
        with pytest.raises(HomeError, match="cannot write to"):
            prepare_private(_own_home / "out")
    finally:
        _own_home.chmod(0o700)


def test_a_command_reports_an_unwritable_home_in_one_line(_own_home: Path) -> None:
    """Catches ``run_for`` letting the error through: every command that
    writes goes through it, so it is the one place to turn it into a line."""
    _own_home.write_text("")

    result = CliRunner().invoke(app, ["embed", "--data-dir", EXAMPLE, "--fake"])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert f"error: cannot write to {_own_home}" in result.output


def test_the_tui_makes_a_private_home_when_only_the_queue_is_in_it(
    _own_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches preparing the home for the cache alone: with ``--cache-dir``
    elsewhere the queue is the first thing written there, by a plain
    ``mkdir`` that leaves the pasted postings readable by everyone."""
    monkeypatch.setattr("lazyapply_core.tui.app.LazyApplyApp.run", lambda self: None)
    options = ["--data-dir", EXAMPLE, "--cache-dir", str(tmp_path), "--fake"]

    result = CliRunner().invoke(app, ["tui", *options])

    assert result.exit_code == 0, result.output
    assert stat.S_IMODE(_own_home.stat().st_mode) == 0o700


def test_the_tui_opens_when_the_output_folder_cannot_be_written(
    _own_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches an unplugged drive locking the owner out of the whole app,
    the settings screen that would fix it included."""
    monkeypatch.setattr("lazyapply_core.tui.app.LazyApplyApp.run", lambda self: None)
    (tmp_path / "drive").touch()
    monkeypatch.setenv("OUT_DIR", str(tmp_path / "drive" / "CVs"))
    options = ["--data-dir", EXAMPLE, "--cache-dir", str(tmp_path), "--fake"]

    result = CliRunner().invoke(app, ["tui", *options])

    assert result.exit_code == 0, result.output


class TestRequireWritable:
    """The check on a folder the user chose, which may be anywhere."""

    def test_a_folder_to_be_created_is_fine_and_is_not_created(self, tmp_path: Path) -> None:
        """Catches a check that makes the folder: asking would leave an empty
        one behind for every path that was tried."""
        require_writable(tmp_path / "a/b")

        assert list(tmp_path.iterdir()) == []

    @pytest.mark.parametrize("place", ["a file", "under a file", "read-only", "a dangling link"])
    def test_what_cannot_be_written_is_one_sentence(self, place: str, tmp_path: Path) -> None:
        """Catches looking only at whether the folder exists. The link is an
        output folder pointing at a drive that is not plugged in: it looks
        missing, but creating a folder there fails."""
        target = tmp_path / "CVs"
        if place == "read-only":
            target.mkdir(mode=0o500)
        elif place == "a dangling link":
            target.symlink_to(tmp_path / "unplugged/CVs")
        else:
            target.write_text("")
        asked = target / "dana-levi" if place == "under a file" else target

        with pytest.raises(HomeError, match=f"^cannot write to {re.escape(str(asked))}$"):
            require_writable(asked)
