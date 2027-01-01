"""``settings.json``: which value wins, what is refused, and what is said about it.

The file is written by one screen and read by every command, so most of these
go through ``load_settings`` or a whole command rather than the parser alone.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from lazyapply_core.cli import app
from lazyapply_core.config import (
    REPO_ROOT,
    BadSettings,
    Source,
    load_settings,
    source_of,
)
from lazyapply_core.domain import Mode
from lazyapply_core.models import ModelJob
from lazyapply_core.settings_file import (
    OFFERED,
    SettingsFileError,
    read_saved,
    write_saved,
)

runner = CliRunner()
EXAMPLE = REPO_ROOT / "data/example"
POSTING = str(EXAMPLE / "roles/strong-match.txt")
SECRET = "secret-value"

_LIMITS = {
    "max_years_back": (1, 50),
    "max_positions": (1, 7),
    "min_projects": (0, 3),
    "max_revisions": (1, 100),
}


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The developer's own variables must not decide which source wins."""
    for name in ("OUT_DIR", "DEFAULT_MODE", "THRESHOLDS", "MODEL_BACKEND", *_LIMITS):
        monkeypatch.delenv(name.upper(), raising=False)


def save(home: Path, text: str | bytes, name: str = "settings.json") -> Path:
    home.mkdir(exist_ok=True)
    path = home / name
    path.write_bytes(text if isinstance(text, bytes) else text.encode())

    return path


def refusal(**saved: Any) -> str:
    with pytest.raises(BadSettings) as caught:
        load_settings(saved=saved)

    return str(caught.value)


# --- Which value wins ---------------------------------------------------------


def test_each_source_beats_the_one_below_it(
    _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the file layered below ``.env``: a value changed on the screen
    would do nothing for anyone with an older one in ``.env``."""
    assert load_settings().max_years_back == 15

    save(_own_home, "MAX_YEARS_BACK=9\n", ".env")
    assert load_settings().max_years_back == 9

    save(_own_home, '{"max_years_back": 8}')
    assert load_settings().max_years_back == 8

    monkeypatch.setenv("MAX_YEARS_BACK", "7")
    assert load_settings().max_years_back == 7


def test_thresholds_merge_across_sources(_own_home: Path) -> None:
    """Catches a layer that replaces ``thresholds`` whole, which would undo
    the two that were not changed."""
    save(_own_home, 'THRESHOLDS={"min_score":60}\n', ".env")
    save(_own_home, '{"thresholds":{"generate_at":0.75}}')

    thresholds = load_settings().thresholds

    assert (thresholds.skip_below, thresholds.generate_at, thresholds.min_score) == (0.60, 0.75, 60)


def test_passing_saved_values_leaves_the_file_unread(_own_home: Path) -> None:
    """Catches ``{}`` taken for "not given", which would put the file back
    under ``eval``, the one command that must not see it."""
    save(_own_home, "{")

    assert load_settings(saved={}).max_years_back == 15
    assert load_settings(saved={"max_years_back": 4}).max_years_back == 4


def test_source_of_each_layer(_own_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a row marked with the wrong source, which is what decides
    whether the screen lets it be edited."""
    assert source_of("max_years_back", {}) is Source.DEFAULT

    save(_own_home, "MAX_YEARS_BACK=9\n", ".env")
    assert source_of("max_years_back", {}) is Source.ENV_FILE
    assert source_of("max_years_back", {"max_years_back": 8}) is Source.SAVED

    monkeypatch.setenv("MAX_YEARS_BACK", "7")
    assert source_of("max_years_back", {"max_years_back": 8}) is Source.ENVIRONMENT


def test_one_threshold_in_the_environment_marks_only_itself(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Catches asking only whether ``THRESHOLDS`` is set: all three rows would
    be locked by one of them."""
    monkeypatch.setenv("THRESHOLDS", '{"min_score":60}')

    assert source_of("thresholds.min_score", {}) is Source.ENVIRONMENT
    assert source_of("thresholds.generate_at", {}) is Source.DEFAULT
    assert source_of("thresholds.generate_at", {"thresholds": {"generate_at": 0.7}}) is Source.SAVED


def test_the_default_mode_is_a_setting() -> None:
    """Catches the mode read as plain text, which matches no ``Mode``."""
    assert load_settings().default_mode is Mode.DEEP
    assert load_settings(saved={"default_mode": "quick"}).default_mode is Mode.QUICK


def test_the_limits_carry_what_was_set() -> None:
    """Catches a limit left out of the object the composer is given: changing
    it would be accepted and do nothing."""
    values = {"max_years_back": 10, "max_positions": 4, "min_projects": 1, "max_revisions": 5}

    assert load_settings(saved=values).limits.model_dump() == values


# --- What is accepted ---------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "value"), [(name, end) for name, ends in _LIMITS.items() for end in ends]
)
def test_both_ends_of_a_limit_load(name: str, value: int) -> None:
    """Catches ``gt`` where ``ge`` belongs."""
    assert getattr(load_settings(saved={name: value}), name) == value


@pytest.mark.parametrize(
    ("name", "value"),
    [(name, end) for name, (low, high) in _LIMITS.items() for end in (low - 1, high + 1)],
)
def test_one_past_either_end_of_a_limit_is_refused(name: str, value: int) -> None:
    """Catches a missing bound. Past these the page runs to two, so the value
    would be accepted and then no CV would ever be made."""
    assert refusal(**{name: value}).startswith(f"{name}: ")


@pytest.mark.parametrize(
    "values",
    [
        {"generate_at": 0, "skip_below": 0},
        {"generate_at": 1, "skip_below": 1},
        {"min_score": 0},
        {"min_score": 100},
    ],
)
def test_both_ends_of_a_threshold_load(values: dict[str, float]) -> None:
    """Catches ``gt`` where ``ge`` belongs, and equal thresholds refused."""
    thresholds = load_settings(saved={"thresholds": values}).thresholds

    assert {name: getattr(thresholds, name) for name in values} == values


@pytest.mark.parametrize(
    ("name", "values"),
    [
        ("generate_at", {"generate_at": -0.01, "skip_below": 0}),
        ("generate_at", {"generate_at": 1.01}),
        ("skip_below", {"skip_below": -0.01}),
        ("skip_below", {"skip_below": 1.01, "generate_at": 1}),
        ("min_score", {"min_score": -1}),
        ("min_score", {"min_score": 101}),
    ],
)
def test_one_past_either_end_of_a_threshold_is_refused(name: str, values: dict[str, float]) -> None:
    """Catches a coverage typed as 80, which nothing could ever reach."""
    assert refusal(thresholds=values).startswith(f"thresholds.{name}: ")


def test_write_from_below_borderline_is_refused(_own_home: Path) -> None:
    """Catches a pair that is accepted and has no effect: below "borderline"
    the verdict is already a refusal. The default is the other half here."""
    message = refusal(thresholds={"generate_at": 0.5})

    assert "generate_at must not be below skip_below" in message
    assert "settings.json" in message


def test_a_tilde_is_expanded_from_any_source(_own_home: Path) -> None:
    """Catches a folder literally named ``~`` in the working directory."""
    expected = Path.home() / "CVs"

    save(_own_home, "OUT_DIR=~/CVs\n", ".env")
    assert load_settings().out_dir == expected

    (_own_home / ".env").unlink()
    save(_own_home, '{"out_dir": "~/CVs"}')
    assert load_settings().out_dir == expected


@pytest.mark.parametrize("folder", ["CVs", "./CVs", "", "  ", "~no-such-account/CVs"])
def test_a_relative_output_folder_is_refused(folder: str) -> None:
    """Catches CVs landing wherever the command happened to be started."""
    assert "must be a full path, or start with ~/" in refusal(out_dir=folder)


# --- What is said about it ----------------------------------------------------


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ('{"voyage_api_key": "secret-value"}', "voyage_api_key"),
        ('{"thresholds": {"generate": "secret-value"}}', "thresholds.generate"),
        ('{"thresholds": "secret-value"}', "thresholds"),
    ],
)
def test_an_unknown_key_is_named_without_its_value(text: str, named: str, _own_home: Path) -> None:
    """Catches a typing mistake that is silently ignored, and a key pasted
    into the wrong file printed to a terminal."""
    save(_own_home, text)

    with pytest.raises(BadSettings) as caught:
        load_settings()

    assert named in str(caught.value)
    assert "settings.json" in str(caught.value)
    assert SECRET not in str(caught.value)


@pytest.mark.parametrize("text", ["{", "[]", "", b"\xff", '{"max_years_back": NaN}', "folder"])
def test_what_is_not_settings_is_one_sentence(text: str | bytes, _own_home: Path) -> None:
    """Catches each way of failing to read it that is not a JSON error."""
    if text == "folder":
        (_own_home / "settings.json").mkdir(parents=True)
    else:
        save(_own_home, text)

    with pytest.raises(BadSettings) as caught:
        load_settings()

    assert "settings.json" in str(caught.value)
    assert "fix or delete" in str(caught.value)
    assert "\n" not in str(caught.value)


def test_the_message_names_the_place_the_value_came_from(
    _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches sending someone to ``.env`` for a value that is not in it, and
    a message that echoes the bad value. The path is cut out before looking
    for it, because a temporary folder can be called ``pytest-1199``."""

    def message() -> str:
        with pytest.raises(BadSettings) as caught:
            load_settings()
        assert str(caught.value).startswith("max_years_back: ")
        assert "99" not in str(caught.value).replace(str(_own_home), "")

        return str(caught.value)

    save(_own_home, "MAX_YEARS_BACK=99\n", ".env")
    assert f"(check {_own_home}/.env)" in message()

    save(_own_home, '{"max_years_back": 99}')
    assert f"(check {_own_home}/settings.json)" in message()

    monkeypatch.setenv("MAX_YEARS_BACK", "99")
    assert "(check the environment)" in message()


def test_thresholds_that_are_not_json_name_their_place(
    _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the other error pydantic-settings raises, which names one of
    its own classes instead of a place."""
    save(_own_home, f"THRESHOLDS={SECRET}\n", ".env")
    with pytest.raises(BadSettings) as caught:
        load_settings()
    assert str(caught.value) == f"thresholds: must be valid JSON (check {_own_home}/.env)"

    monkeypatch.setenv("THRESHOLDS", SECRET)
    with pytest.raises(BadSettings) as caught:
        load_settings()
    assert str(caught.value) == "thresholds: must be valid JSON (check the environment)"


def test_an_env_file_that_is_not_text_is_one_sentence(_own_home: Path) -> None:
    """Catches ``.env`` saved in another encoding: a traceback that quotes
    the bytes around the bad one, in the file that holds the key."""
    save(_own_home, b"VOYAGE_API_KEY=\xff" + SECRET.encode(), ".env")

    with pytest.raises(BadSettings) as caught:
        load_settings()

    assert str(caught.value) == f"cannot read {_own_home}/.env"


COMMANDS = {
    "fit": ["fit", POSTING],
    "cv": ["cv", POSTING],
    "plan": ["plan", POSTING],
    "cost": ["cost"],
    "ingest": ["ingest"],
    "tui": ["tui"],
}


def invoke(command: str, cache: Path) -> Any:
    if command == "init":
        facts = ("--profile", "main", "--full-name", "Dana Levi", "--email", "dana@example.com")

        return runner.invoke(
            app, ["init", *facts, "--location", "Tel Aviv", "--headline", "Engineer"]
        )
    where = ["--data-dir", str(EXAMPLE), "--cache-dir", str(cache)]

    return runner.invoke(app, [*COMMANDS[command], *where])


@pytest.mark.parametrize("broken", ["file", "MODEL_BACKEND", "THRESHOLDS"])
@pytest.mark.parametrize("command", [*COMMANDS, "init"])
def test_every_command_stops_in_one_sentence(
    command: str,
    broken: str,
    _own_home: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Catches a command that loads settings its own way: a traceback, which
    quotes the value that may be a key."""
    if broken == "file":
        save(_own_home, json.dumps({"max_years_back": SECRET}))
    else:
        monkeypatch.setenv(broken, SECRET)

    result = invoke(command, tmp_path)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "error: " in result.output
    assert command == "init" or result.output.startswith("error: ")
    assert SECRET not in result.output


def test_eval_ignores_the_file(_own_home: Path, seeded_cache: Path) -> None:
    """Catches a personal threshold changing the measured numbers."""
    args = ["eval", "--retrieval-only", "--fake", "--data-dir", str(EXAMPLE)]
    args += ["--cache-dir", str(seeded_cache)]
    shipped = runner.invoke(app, args)
    save(_own_home, '{"thresholds": {"min_score": 100}}')

    assert shipped.exit_code == 0, shipped.output
    assert runner.invoke(app, args).output == shipped.output


# --- The output folder --------------------------------------------------------


def test_a_missing_drive_stops_before_anything_is_paid_for(_own_home: Path, tmp_path: Path) -> None:
    """Catches finding out when the PDF is written, after Claude was paid.
    ``cost`` writes no CV, so an unplugged drive is none of its business."""
    drive, cache = tmp_path / "volumes", tmp_path / "cache"
    drive.mkdir(mode=0o500)
    save(_own_home, json.dumps({"out_dir": str(drive / "usb/CVs")}))

    stopped = invoke("cv", cache)

    assert stopped.exit_code == 1
    assert f"error: cannot write to {drive}/usb/CVs" in stopped.output
    assert [path for path in cache.rglob("*") if path.name != "usage.jsonl"] == []
    assert invoke("cost", cache).exit_code == 0


# --- Writing it ---------------------------------------------------------------


def test_what_is_written_is_read_back_from_a_private_home(_own_home: Path) -> None:
    """Catches a first save that creates the home itself, readable by every
    account: the key goes in the same folder later."""
    values = {"out_dir": "~/קורות חיים", "thresholds": {"min_score": 60}}

    write_saved(values)

    assert read_saved() == values
    assert _own_home.stat().st_mode & 0o777 == 0o700
    text = (_own_home / "settings.json").read_text(encoding="utf-8")
    assert text.endswith("}\n")
    assert "קורות" in text


def test_every_offered_name_is_a_setting() -> None:
    """Catches a name in the list that ``Settings`` ignores: it would be saved,
    shown as changed, and have no effect."""
    settings = load_settings()

    for name in OFFERED:
        value: Any = settings
        for part in name.split("."):
            value = getattr(value, part)
        assert value is not None
    assert len(OFFERED) == 13


def test_every_job_has_a_row() -> None:
    """Catches a fifth job added to ``ModelJob`` that nobody can choose a model
    for: its error would send the user to a row that is not there."""
    assert [name for name in OFFERED if name in set(ModelJob)] == [job.value for job in ModelJob]


def test_no_file_is_no_settings() -> None:
    """Catches an error on the first run, when nothing was ever changed."""
    assert read_saved() == {}


def test_reading_a_broken_file_is_its_own_error(_own_home: Path) -> None:
    """Catches a bare ``JSONDecodeError``, whose text means nothing to a user."""
    save(_own_home, "{")

    with pytest.raises(SettingsFileError, match="fix or delete"):
        read_saved()
