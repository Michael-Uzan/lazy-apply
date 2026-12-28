"""``lazyapply init``: what it asks, what it prints, and what it leaves alone."""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import Result
from typer.testing import CliRunner

from home_fixtures import add_profile
from lazyapply_core import checks
from lazyapply_core.checks import Check
from lazyapply_core.cli import app
from lazyapply_core.home import default_profile, profile_names
from lazyapply_core.ingest.profile import load_profile

ANSWERS = "software\nDana Levi\ndana@example.com\nSenior Full-Stack Engineer\n"
FACTS = (
    *("--full-name", "Dana Levi"),
    *("--email", "dana@example.com"),
    *("--headline", "Senior Full-Stack Engineer"),
)
QUESTIONS = ("Profile name", "Full name", "Email", "Headline")


@pytest.fixture(autouse=True)
def _checks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every check passes, whatever this machine has."""
    monkeypatch.delenv("MODEL_BACKEND", raising=False)
    monkeypatch.setattr(checks, "renderer_check", lambda: Check(True, "PDF renderer and Arial"))
    monkeypatch.setattr(checks, "claude_check", lambda: Check(True, "claude found"))
    monkeypatch.setattr(checks, "key_check", lambda _: Check(True, "VOYAGE_API_KEY"))


def init(*args: str, answers: str = "") -> Result:
    return CliRunner().invoke(app, ["init", *args], input=answers)


def contents(folder: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def refused(result: Result, message: str) -> None:
    """One sentence and exit code 1, never a traceback."""
    assert result.exit_code == 1, result.output
    assert isinstance(result.exception, SystemExit)
    assert message in result.output
    assert result.output.startswith("error: ")
    assert result.output.count("\n") == 1


def test_the_questions_make_a_profile(_own_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a report that does not say what was made, what is missing and
    what to do next, in that order."""
    monkeypatch.setattr(checks, "key_check", lambda _: Check(False, "VOYAGE_API_KEY: add it"))

    result = init(answers=ANSWERS)

    assert result.exit_code == 0, result.output
    asked = [result.output.index(question) for question in QUESTIONS]
    assert asked == sorted(asked)
    width = len(f"{_own_home}/profiles/dana-levi/")
    assert result.output.endswith(
        f"created   {_own_home}/profiles/software/profile.json\n"
        f"created   {_own_home}/profiles/dana-levi/   (a fictional sample to try and copy from)\n"
        f"created   {f'{_own_home}/EVIDENCE.md':<{width}}   (how to write evidence)\n"
        f"created   {f'{_own_home}/.env':<{width}}   (add your Voyage key)\n"
        "\n"
        "ok        claude found\n"
        "ok        PDF renderer and Arial\n"
        "missing   VOYAGE_API_KEY: add it\n"
        "\n"
        "Next: write evidence in profiles/software/evidence/ as EVIDENCE.md describes,\n"
        "or try the sample:\n"
        "  lazyapply tui --profile dana-levi --fake --top-k 5\n"
    )
    profile = load_profile(_own_home / "profiles/software/profile.json")
    assert (profile.name, profile.email) == ("Dana Levi", "dana@example.com")
    assert default_profile() == "software"


def test_enter_names_the_profile_main(_own_home: Path) -> None:
    """Catches a name with no default: the first question would be the one a
    newcomer has no answer to."""
    result = init(answers=ANSWERS.replace("software", "", 1))

    assert result.exit_code == 0, result.output
    assert "Profile name [main]:" in result.output
    assert default_profile() == "main"


def test_options_replace_every_question(_own_home: Path) -> None:
    """Catches a prompt left behind, which would hang a script, and a second
    run of the same script that fails because the profile is there."""
    result = init("--profile", "software", *FACTS)
    assert result.exit_code == 0, result.output
    assert not any(f"{question}:" in result.output for question in QUESTIONS)
    before = contents(_own_home)

    again = init("--profile", "software", *FACTS)

    assert again.exit_code == 0, again.output
    assert contents(_own_home) == before


def test_facts_for_an_existing_profile_are_not_silently_dropped(_own_home: Path) -> None:
    """Catches ``init --email new@...`` ending in ``ok`` lines: the user would
    think the address on the next CV had changed."""
    init("--profile", "software", *FACTS)

    for args in (("--profile", "software"), ()):
        result = init(*args, "--email", "new@example.com")

        assert result.exit_code == 0, result.output
        assert "not used" in result.output
        assert "new@example.com" not in (_own_home / "profiles/software/profile.json").read_text()


def test_a_second_run_asks_nothing_and_checks_again(_own_home: Path) -> None:
    """Catches asking for a second profile each time ``init`` is run to see
    whether the machine is ready."""
    init(answers=ANSWERS)

    result = init()

    assert result.exit_code == 0, result.output
    assert result.output == (
        "ok        claude found\nok        PDF renderer and Arial\nok        VOYAGE_API_KEY\n"
    )


def test_a_named_new_profile_is_added_beside_others(_own_home: Path) -> None:
    """Catches ``--profile`` ignored once a profile exists, and the new one
    becoming the default."""
    init(answers=ANSWERS)

    result = init("--profile", "mechanical", *FACTS)

    assert result.exit_code == 0, result.output
    assert "profiles/mechanical/evidence/" in result.output
    assert profile_names() == ("dana-levi", "mechanical", "software")
    assert default_profile() == "software"


def test_a_repair_points_at_a_profile_that_exists(_own_home: Path) -> None:
    """Catches a ``Next:`` line built from the answers, when none were asked."""
    add_profile(_own_home, "software")

    result = init()

    assert result.exit_code == 0, result.output
    assert "write evidence in profiles/software/evidence/" in result.output


def test_giving_up_at_a_question_creates_nothing(_own_home: Path) -> None:
    """Catches creating files as the answers come in: the half-made profile
    would stop the next run from asking again."""
    result = init(answers="software\n")

    assert result.exit_code == 1
    assert not _own_home.exists()


def test_a_bad_answer_is_asked_again(_own_home: Path) -> None:
    """Catches losing every answer to one typo in the last."""
    answers = ANSWERS.replace("software\n", "My Profile\ndana-levi\nsoftware\n")
    answers = answers.replace("dana@example.com\n", "dana\ndana@example.com\n")

    result = init(answers=answers)

    assert result.exit_code == 0, result.output
    assert result.output.count("Error: ") == 3
    profile = load_profile(_own_home / "profiles/software/profile.json")
    assert profile.email == "dana@example.com"


@pytest.mark.parametrize(
    ("option", "value", "message"),
    [
        ("--profile", "My Profile", "--profile: use lowercase letters"),
        ("--profile", "../outside", "--profile: use lowercase letters"),
        ("--profile", "dana-levi", "--profile: dana-levi is the sample"),
        ("--email", "dana", "--email: "),
        ("--location", "  ", "--location: cannot be empty"),
    ],
)
def test_a_bad_option_is_one_sentence(
    option: str, value: str, message: str, _own_home: Path
) -> None:
    """Catches asking a script the question again, and creating the rest of
    the home on the way to refusing."""
    refused(init("--profile", "software", *FACTS, option, value), message)

    assert not _own_home.exists()


def test_the_renderer_loads_before_the_first_question(
    _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches checking the renderer last, beside its line in the report. Its
    first import may relaunch the process, and the answers would be lost."""

    def relaunched() -> Check:
        raise SystemExit(0)

    monkeypatch.setattr(checks, "renderer_check", relaunched)

    assert "Profile name" not in init(answers=ANSWERS).output


def test_a_missing_check_does_not_fail_init(
    _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches exit 1 for a machine that is not ready yet: the files were
    made, and a script would take the run for a failure."""
    monkeypatch.setattr(checks, "renderer_check", lambda: Check(False, "renderer"))
    monkeypatch.setattr(checks, "claude_check", lambda: Check(False, "claude"))
    monkeypatch.setattr(checks, "key_check", lambda _: Check(False, "key"))

    result = init(answers=ANSWERS)

    assert result.exit_code == 0, result.output
    assert result.output.count("missing   ") == 3


def test_the_key_is_never_printed(_own_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a check that shows what it found: the output is what people
    paste into an issue."""
    monkeypatch.undo()
    monkeypatch.setenv("LAZYAPPLY_HOME", str(_own_home))
    monkeypatch.setenv("MODEL_BACKEND", "api")
    monkeypatch.setenv("VOYAGE_API_KEY", "secret-value")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret-value")

    result = init(answers=ANSWERS)

    assert result.exit_code == 0, result.output
    assert "ok        VOYAGE_API_KEY\n" in result.output
    assert "secret-value" not in result.output


@pytest.mark.parametrize(("key", "line"), [("", "missing   "), ("some-key", "ok        ")])
def test_the_api_backend_is_checked_for_its_own_key(
    key: str, line: str, _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches asking for Claude Code from someone who chose not to use it."""
    monkeypatch.setenv("MODEL_BACKEND", "api")
    monkeypatch.setenv("ANTHROPIC_API_KEY", key)

    result = init(answers=ANSWERS)

    assert f"{line}ANTHROPIC_API_KEY" in result.output
    assert "claude found" not in result.output


def test_a_bad_setting_is_one_line_without_its_value(
    _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches pydantic's report, which is a traceback that quotes the value:
    for a line pasted into the wrong place, that is the key."""
    monkeypatch.setenv("MODEL_BACKEND", "secret-value")

    result = init(answers=ANSWERS)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "error: model_backend: " in result.output
    assert "secret-value" not in result.output


@pytest.mark.parametrize("broken", ["a file", "read-only"])
def test_a_home_that_cannot_be_written_is_one_sentence(broken: str, _own_home: Path) -> None:
    """Catches a traceback, and five questions asked before finding out."""
    if broken == "a file":
        _own_home.write_text("")
    else:
        _own_home.mkdir(mode=0o500)

    try:
        refused(init(answers=ANSWERS), f"cannot write to {_own_home}")
    finally:
        _own_home.chmod(0o700)


def test_a_home_others_can_read_is_pointed_out(_own_home: Path) -> None:
    """Catches silence about a home someone made with ``mkdir``: its mode is
    kept, because they may have meant it, but contact details are inside."""
    _own_home.mkdir(mode=0o755)
    _own_home.chmod(0o755)

    result = init(answers=ANSWERS)

    assert result.exit_code == 0, result.output
    assert f"chmod 700 {_own_home}" in result.output
    _own_home.chmod(0o700)
    assert "chmod" not in init().output


def test_init_does_not_ask_for_location(_own_home: Path) -> None:
    """Catches a location prompt left in the questions: the answers here carry
    no location line, so a fifth prompt would swallow the headline as its
    answer and leave the profile with no headline."""
    result = init(answers=ANSWERS)

    assert result.exit_code == 0, result.output
    assert "Location" not in result.output
    profile = load_profile(_own_home / "profiles/software/profile.json")
    assert (profile.location, profile.headline) == ("", "Senior Full-Stack Engineer")


def test_a_location_option_is_still_stored(_own_home: Path) -> None:
    """Catches dropping the option along with the question: a script that
    passes --location would lose the value without a word."""
    result = init("--profile", "software", *FACTS, "--location", "Tel Aviv")

    assert result.exit_code == 0, result.output
    profile = load_profile(_own_home / "profiles/software/profile.json")
    assert profile.location == "Tel Aviv"


def test_location_help_does_not_claim_it_is_printed() -> None:
    """Catches help text that still says the CV prints the location, which it
    stopped doing: a user would fill it in expecting to see it on the page."""
    result = CliRunner().invoke(app, ["init", "--help"], env={"COLUMNS": "200"})

    location_help = result.output.split("--location")[1].split("--headline")[0]
    assert "Printed on the CV" not in location_help
    assert "relocation" in location_help
