"""``--profile``, ``--data-dir`` and the ``profile`` commands, through the CLI."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import click
import pytest
import typer
from click.testing import Result
from typer.testing import CliRunner

from home_fixtures import EXAMPLE, add_profile
from lazyapply_core.cli import app

STRONG = str(EXAMPLE / "roles/strong-match.txt")


def run(*args: str) -> Result:
    return CliRunner().invoke(app, list(args))


def refused(result: Result, message: str) -> None:
    """One sentence and exit code 1, never a traceback."""
    assert result.exit_code == 1, result.output
    assert isinstance(result.exception, SystemExit)
    assert result.output == f"error: {message}\n"


def _commands(command: click.Command, path: str = "") -> Iterator[tuple[str, click.Command]]:
    children = getattr(command, "commands", None)
    if children is None:
        yield path.strip(), command
        return
    for name, child in children.items():
        yield from _commands(child, f"{path} {name}")


def test_every_command_with_data_dir_takes_profile() -> None:
    """Catches a command left behind: it would use the default profile and
    offer no way to say otherwise. ``init`` is the exception: its ``--profile``
    names one to create."""
    options = {
        name: {opt for param in command.params for opt in param.opts}
        for name, command in _commands(typer.main.get_command(app))
    }
    with_data_dir = {name for name, opts in options.items() if "--data-dir" in opts}

    assert with_data_dir
    with_profile = {name for name, opts in options.items() if "--profile" in opts}
    assert with_profile == with_data_dir | {"init"}


def test_a_named_profile_is_the_one_used(_own_home: Path) -> None:
    """Catches an option that is accepted and then ignored."""
    add_profile(_own_home, "software")
    mechanical = add_profile(_own_home, "mechanical")
    facts = (mechanical / "profile.json").read_text()
    (mechanical / "profile.json").write_text(facts.replace("Dana Levi", "Noa Levi"))

    result = run("profile", "show", "--profile", "mechanical")

    assert result.exit_code == 0, result.output
    assert "Noa Levi" in result.output


def test_profile_and_data_dir_together_are_refused(_own_home: Path) -> None:
    """Catches one of the two winning silently."""
    add_profile(_own_home, "software")

    refused(
        run("profile", "show", "--profile", "software", "--data-dir", str(EXAMPLE)),
        "pass --profile or --data-dir, not both",
    )


def test_a_copied_folder_with_the_old_id_is_refused(_own_home: Path) -> None:
    """Catches a copied profile that kept its id: the two would share a queue
    and a cache key while looking like two profiles."""
    add_profile(_own_home, "copy", profile_id="dana-levi")

    refused(
        run("profile", "show", "--profile", "copy"),
        "profile folder 'copy' holds profile_id 'dana-levi' in profile.json; make them the same",
    )


def test_data_dir_is_exempt_from_the_id_check() -> None:
    """Catches checking every folder: the sample is called ``example`` and
    holds ``dana-levi``, so every documented command would stop."""
    result = run("profile", "show", "--data-dir", str(EXAMPLE))

    assert result.exit_code == 0, result.output


def test_data_dir_needs_no_init(_own_home: Path) -> None:
    """Catches demanding a home for a run that names its own data, and then
    taking the home its cache created for one that ``init`` made."""
    first = run("fit", STRONG, "--data-dir", str(EXAMPLE), "--fake")
    assert first.exit_code == 0, first.output
    assert _own_home.is_dir()

    refused(
        run("fit", STRONG, "--fake"),
        f"no home folder at {_own_home}; run `lazyapply init` first",
    )


def test_profile_list_marks_the_default(_own_home: Path) -> None:
    """Catches a list that says which profiles exist and not which is used."""
    add_profile(_own_home, "software")
    add_profile(_own_home, "mechanical")
    (_own_home / "default-profile").write_text("software\n")

    assert run("profile", "list").output == "  mechanical\n* software\n"


def test_profile_list_without_a_home_says_to_run_init(_own_home: Path) -> None:
    """Catches printing nothing, which reads as a broken command."""
    refused(run("profile", "list"), f"no home folder at {_own_home}; run `lazyapply init` first")


def test_profile_use_writes_the_default(_own_home: Path) -> None:
    """Catches ``use`` accepting a typo, and changing the file on the way to
    refusing it."""
    add_profile(_own_home, "a")
    add_profile(_own_home, "b")

    assert run("profile", "use", "b").exit_code == 0
    stored = _own_home / "default-profile"
    assert stored.read_text().strip() == "b"

    refused(run("profile", "use", "nope"), "no profile named 'nope'; there are: a, b")
    assert stored.read_text().strip() == "b"


def test_profile_use_in_a_read_only_home_is_one_sentence(_own_home: Path) -> None:
    """Catches the ``PermissionError`` from the write reaching the user."""
    add_profile(_own_home, "a")
    _own_home.chmod(0o500)
    try:
        refused(run("profile", "use", "a"), f"cannot write to {_own_home}")
    finally:
        _own_home.chmod(0o700)


@pytest.mark.parametrize("mode", [[], ["--cv"]], ids=["retrieval", "cv"])
def test_eval_without_the_golden_set_says_it_needs_a_clone(
    mode: list[str], tmp_path: Path, _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches ``golden set not found`` with a path inside uv's tool folder,
    which tells someone who installed the tool nothing they can act on."""
    add_profile(_own_home, "software")
    monkeypatch.setattr("lazyapply_core.cli.eval.DEFAULT_GOLDEN_PATH", tmp_path / "golden.yaml")

    result = run("eval", *mode, "--fake")

    assert result.exit_code == 1
    assert "needs a clone of the repository" in result.output
    assert result.output.count("\n") == 1


@pytest.mark.parametrize("mode", [[], ["--cv"]], ids=["retrieval", "cv"])
def test_eval_on_a_profile_without_the_labelled_postings_is_one_sentence(
    mode: list[str], _own_home: Path
) -> None:
    """Catches the ``FileNotFoundError``: the golden set labels the sample's
    postings, and a profile of one's own does not hold them. Also catches the
    hint about the fake extractor being added to an unrelated mistake."""
    folder = add_profile(_own_home, "software")
    shutil.rmtree(folder / "roles")

    result = run("eval", *mode, "--fake")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert str(folder / "roles/strong-match.txt") in result.output
    assert result.output.count("\n") == 1
