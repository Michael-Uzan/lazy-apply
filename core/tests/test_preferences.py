"""Changing one setting: what is saved, and what a refusal leaves behind.

The screen and nothing else calls these. They are tested without it, because
every rule here is about the file.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from lazyapply_core import settings_file
from lazyapply_core.config import BadSettings, Settings, Source, load_settings
from lazyapply_core.domain import Mode
from lazyapply_core.home import HomeError
from lazyapply_core.preferences import change, reset, sources, value_of
from lazyapply_core.settings_file import OFFERED


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The developer's own variables must not decide which source wins."""
    for name in OFFERED:
        monkeypatch.delenv(name.partition(".")[0].upper(), raising=False)


@pytest.fixture
def home(_own_home: Path) -> Path:
    _own_home.mkdir()

    return _own_home


def saved(home: Path) -> dict[str, Any]:
    values: dict[str, Any] = json.loads((home / "settings.json").read_text())

    return values


def save(home: Path, values: dict[str, Any]) -> bytes:
    (home / "settings.json").write_text(json.dumps(values))

    return (home / "settings.json").read_bytes()


# --- Changing -----------------------------------------------------------------


def test_a_change_is_saved_and_returned(home: Path) -> None:
    """Catches a change that returns the new value without storing it, or
    stores it and hands back the settings as they were."""
    changed = change("max_years_back", 10, current=load_settings())

    assert changed.max_years_back == 10
    assert load_settings().max_years_back == 10
    assert saved(home) == {"max_years_back": 10}


def test_only_what_was_changed_is_stored(home: Path) -> None:
    """Catches the whole thresholds object written out: a better default in a
    later version would never reach this user."""
    changed = change("thresholds.generate_at", 0.75, current=load_settings())

    assert saved(home) == {"thresholds": {"generate_at": 0.75}}
    assert value_of(changed, "thresholds.generate_at") == 0.75
    assert value_of(changed, "thresholds.min_score") == 70


def test_a_mode_is_stored_as_its_word(home: Path) -> None:
    """Catches an enum written in a form the file cannot be read back from."""
    assert change("default_mode", Mode.QUICK, current=load_settings()).default_mode is Mode.QUICK
    assert saved(home) == {"default_mode": "quick"}


def test_a_default_typed_by_hand_is_stored(home: Path) -> None:
    """Catches dropping a value because it equals the default: the older one
    in ``.env`` would then win over what was just typed."""
    (home / ".env").write_text("MAX_YEARS_BACK=9\n")

    assert change("max_years_back", 15, current=load_settings()).max_years_back == 15
    assert load_settings().max_years_back == 15


def test_another_windows_change_survives(home: Path) -> None:
    """Catches writing back what was read at start, which undoes whatever a
    second window saved since."""
    current = load_settings()
    save(home, {"max_revisions": 5})

    changed = change("max_years_back", 10, current=current)

    assert saved(home) == {"max_revisions": 5, "max_years_back": 10}
    assert changed.max_revisions == 5


def test_the_folder_is_stored_as_typed(home: Path, tmp_path: Path) -> None:
    """Catches the expanded path stored, which names this account on another
    computer, and a folder created before any CV needs it."""
    target = tmp_path / "new"
    changed = change("out_dir", "~/lazyapply-no-such-folder", current=load_settings())

    assert saved(home) == {"out_dir": "~/lazyapply-no-such-folder"}
    assert changed.out_dir == Path.home() / "lazyapply-no-such-folder"
    assert not changed.out_dir.exists()

    change("out_dir", str(target), current=changed)
    assert not target.exists()


def test_the_chosen_data_and_cache_folders_survive(home: Path, tmp_path: Path) -> None:
    """Catches settings reloaded without ``--data-dir`` and ``--cache-dir``: the
    app would go on with another profile after the first edit."""
    current = load_settings(tmp_path / "data", tmp_path / "cache")

    for result in (
        change("max_years_back", 10, current=current),
        reset("max_years_back", current=current),
    ):
        assert (result.data_dir, result.cache_dir) == (tmp_path / "data", tmp_path / "cache")


# --- Going back ---------------------------------------------------------------


def test_reset_goes_back_to_the_source_below(home: Path) -> None:
    """Catches a reset that stores the default, which would still hide the
    value in ``.env``."""
    (home / ".env").write_text("MAX_YEARS_BACK=9\n")
    save(home, {"max_years_back": 10, "max_revisions": 5})

    assert reset("max_years_back", current=load_settings()).max_years_back == 9
    assert saved(home) == {"max_revisions": 5}


def test_resetting_the_last_threshold_removes_the_group(home: Path) -> None:
    """Catches an empty ``thresholds`` left behind, and a reset that drops the
    other thresholds with it."""
    save(home, {"thresholds": {"min_score": 60, "generate_at": 0.7}})

    reset("thresholds.min_score", current=load_settings())
    assert saved(home) == {"thresholds": {"generate_at": 0.7}}

    reset("thresholds.generate_at", current=load_settings())
    assert saved(home) == {}


@pytest.mark.parametrize("name", ["max_years_back", "thresholds.min_score"])
def test_resetting_what_is_not_saved_changes_nothing(name: str, home: Path) -> None:
    """Catches a ``KeyError``, and a file created to say nothing."""
    reset(name, current=load_settings())
    assert not (home / "settings.json").exists()

    before = save(home, {"max_revisions": 5})
    reset(name, current=load_settings())
    assert (home / "settings.json").read_bytes() == before


def test_a_reset_that_leaves_a_bad_pair_is_refused(home: Path) -> None:
    """Catches checking changes and not resets: the default "borderline from"
    is above the "write from" that stays, and no command would start again."""
    before = save(home, {"thresholds": {"generate_at": 0.5, "skip_below": 0.4}})

    with pytest.raises(BadSettings):
        reset("thresholds.skip_below", current=load_settings())

    assert (home / "settings.json").read_bytes() == before


# --- Refusals -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("max_years_back", 51),
        ("thresholds.generate_at", 0.5),
        ("out_dir", "CVs"),
        ("out_dir", "{tmp}/a-file"),
        ("out_dir", "{tmp}/locked/CVs"),
    ],
)
def test_a_refused_change_leaves_the_file_alone(
    name: str, value: object, home: Path, tmp_path: Path
) -> None:
    """Catches writing first and checking after: the next command would stop
    on a file the screen itself broke."""
    (tmp_path / "a-file").touch()
    (tmp_path / "locked").mkdir(mode=0o500)
    if isinstance(value, str):
        value = value.replace("{tmp}", str(tmp_path))
    before = save(home, {"max_revisions": 5})

    with pytest.raises((BadSettings, HomeError)):
        change(name, value, current=load_settings())

    assert (home / "settings.json").read_bytes() == before


def test_a_failed_write_leaves_the_file_alone(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches the error swallowed, so the screen shows a value nothing kept."""

    def full_disk(path: Path, text: str) -> None:
        raise OSError("No space left on device")

    before = save(home, {"max_revisions": 5})
    monkeypatch.setattr(settings_file, "write_text_atomic", full_disk)

    with pytest.raises(OSError, match="No space"):
        change("max_years_back", 10, current=load_settings())

    assert (home / "settings.json").read_bytes() == before


@pytest.mark.parametrize("call", ["change", "reset"])
def test_a_broken_file_is_not_overwritten(call: str, home: Path) -> None:
    """Review Focus 3. Catches a file broken by hand taken for an empty one:
    every other setting in it would be lost with the next edit."""
    current = load_settings()
    (home / "settings.json").write_text("{")

    with pytest.raises(BadSettings, match="fix or delete"):
        if call == "change":
            change("max_years_back", 10, current=current)
        else:
            reset("max_years_back", current=current)

    assert (home / "settings.json").read_text() == "{"


def test_env_is_never_written(home: Path) -> None:
    """Catches a setting saved into the file that holds the key."""
    env = home / ".env"
    env.write_text("# mine\nMAX_YEARS_BACK=9\n")
    before = (env.read_bytes(), env.stat().st_mtime_ns)

    reset("max_years_back", current=change("max_years_back", 10, current=load_settings()))

    assert (env.read_bytes(), env.stat().st_mtime_ns) == before


# --- Reading ------------------------------------------------------------------


def test_every_offered_setting_has_a_value_and_a_source(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a name that cannot be followed, and one source reported for all."""
    (home / ".env").write_text("MAX_REVISIONS=9\n")
    save(home, {"thresholds": {"min_score": 60}})
    monkeypatch.setenv("MAX_POSITIONS", "5")

    settings: Settings = load_settings()
    found = sources()

    assert all(value_of(settings, name) is not None for name in OFFERED)
    assert tuple(found) == OFFERED
    assert {name: source for name, source in found.items() if source is not Source.DEFAULT} == {
        "max_positions": Source.ENVIRONMENT,
        "max_revisions": Source.ENV_FILE,
        "thresholds.min_score": Source.SAVED,
    }


@pytest.mark.parametrize(
    ("file", "content"),
    [("settings.json", b"{"), (".env", b"KEY=\xff"), (".env", b"THRESHOLDS=x\n")],
)
def test_sources_of_a_broken_file_is_one_sentence(file: str, content: bytes, home: Path) -> None:
    """Catches the raw error of whichever file was broken while the app was
    open: the settings screen would close it with a traceback."""
    (home / file).write_bytes(content)

    with pytest.raises(BadSettings):
        sources()
