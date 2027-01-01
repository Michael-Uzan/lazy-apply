"""The settings screen, driven by Textual's pilot over a real ``settings.json``."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from textual.pilot import Pilot
from textual.widgets import Input

from dashboard_fixtures import Harness
from lazyapply_core import preferences
from lazyapply_core.models import VERSIONS
from lazyapply_core.settings_file import OFFERED
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.settings_screen import SettingsChanged, SettingsScreen
from tui_fixtures import drive

Scenario = Callable[[Pilot[None], SettingsScreen], Awaitable[None]]


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The developer's own variables must not lock a row."""
    for name in OFFERED:
        monkeypatch.delenv(name.partition(".")[0].upper(), raising=False)


@pytest.fixture
def home(_own_home: Path) -> Path:
    _own_home.mkdir()

    return _own_home


def saved(home: Path) -> dict[str, Any]:
    values: dict[str, Any] = json.loads((home / "settings.json").read_text())

    return values


def on_settings(cache: Path, scenario: Scenario, size: tuple[int, int] = (100, 40)) -> Harness:
    """Run ``scenario`` on the Settings tab."""
    harness = Harness(cache)

    async def run() -> None:
        async with harness.app.run_test(size=size) as pilot:
            await pilot.press("1")
            await pilot.pause()
            screen = harness.app.screen
            assert isinstance(screen, SettingsScreen)
            await scenario(pilot, screen)

    drive(run)

    return harness


async def go_to(pilot: Pilot[None], name: str) -> None:
    await pilot.press(*["down"] * OFFERED.index(name))


async def retype(pilot: Pilot[None], text: str) -> None:
    """Into the open field, over what it holds, then ``enter``."""
    await pilot.press("ctrl+a", "ctrl+k", *text, "enter")
    await pilot.pause()


def open_fields(screen: SettingsScreen) -> list[Input]:
    return [field for field in screen.query(Input) if field.display]


def notices(screen: SettingsScreen) -> str:
    return "\n".join(notice.message for notice in screen.app._notifications)


def test_settings_shows_its_rows_and_esc_stays(home: Path, seeded_cache: Path) -> None:
    """Catches ``esc`` with no field open closing the tab: a tab has nothing under it."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        assert "Output folder" in screen.row_text("out_dir")
        await pilot.press("escape")
        await pilot.pause()
        assert pilot.app.screen is screen

    on_settings(seeded_cache, scenario)


def listen(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """``max_years_back`` from each ``SettingsChanged`` the app receives.

    On the class, because Textual looks a handler up there. Gate 3 adds the
    real one; until then nothing else would hear the message."""
    told: list[int] = []

    def heard(app: LazyApplyApp, message: SettingsChanged) -> None:
        told.append(message.settings.max_years_back)

    monkeypatch.setattr(LazyApplyApp, "on_settings_changed", heard, raising=False)

    return told


def test_an_edit_is_saved(home: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a value that changes on the screen and not in the file, or the
    reverse, and a change the rest of the app is never told about."""
    told = listen(monkeypatch)

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "max_years_back")
        await pilot.press("enter")
        await retype(pilot, "10")
        assert open_fields(screen) == []
        assert screen.row_text("max_years_back").split() == ["▸", "Years", "back", "10", "changed"]
        assert told == [10]

    on_settings(seeded_cache, scenario)
    assert saved(home) == {"max_years_back": 10}


def test_a_refused_value_stays_in_the_field(home: Path, seeded_cache: Path) -> None:
    """Catches a field that closes or empties on a mistake, so the user types
    it all again without knowing why."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "max_years_back")
        await pilot.press("enter")
        await retype(pilot, "99")
        (field,) = open_fields(screen)
        assert (field.value, field.has_focus) == ("99", True)
        assert "use a whole number, 1 to 50" in screen.help_text()
        await retype(pilot, "10")
        assert open_fields(screen) == []
        assert "use a whole number" not in screen.help_text()

    on_settings(seeded_cache, scenario)
    assert saved(home) == {"max_years_back": 10}


def test_a_pair_that_disagrees_is_refused_in_the_field(home: Path, seeded_cache: Path) -> None:
    """Catches a refusal that only the whole result can find, escaping as a
    traceback because the one value was fine."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "thresholds.generate_at")
        await pilot.press("enter")
        await retype(pilot, "50")
        assert [field.value for field in open_fields(screen)] == ["50"]
        assert "must not be below" in screen.help_text()

    on_settings(seeded_cache, scenario)
    assert not (home / "settings.json").exists()


def test_esc_in_a_field_cancels_only_the_edit(home: Path, seeded_cache: Path) -> None:
    """Catches ``esc`` closing the whole screen, or leaving the typed value."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "max_years_back")
        await pilot.press("enter", "ctrl+a", "ctrl+k", "9", "escape")
        await pilot.pause()
        assert pilot.app.screen is screen
        assert open_fields(screen) == []
        assert screen.row_text("max_years_back").split()[-1] == "15"
        await pilot.press("enter")
        assert [field.value for field in open_fields(screen)] == ["15"]

    on_settings(seeded_cache, scenario)
    assert not (home / "settings.json").exists()


def test_enter_on_an_unchanged_value_saves_nothing(home: Path, seeded_cache: Path) -> None:
    """Catches a look at a field pinning today's default for good."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await pilot.press("enter", "enter")
        await pilot.pause()
        assert open_fields(screen) == []
        assert "changed" not in screen.row_text("out_dir")

    on_settings(seeded_cache, scenario)
    assert not (home / "settings.json").exists()


def test_enter_switches_the_mode(home: Path, seeded_cache: Path) -> None:
    """Catches a text field for a choice of two, and a switch that only goes
    one way."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "default_mode")
        await pilot.press("enter")
        await pilot.pause()
        assert open_fields(screen) == []
        assert "quick" in screen.row_text("default_mode")
        assert saved(home) == {"default_mode": "quick"}
        await pilot.press("enter")
        await pilot.pause()
        assert "deep" in screen.row_text("default_mode").split()

    on_settings(seeded_cache, scenario)


def test_d_goes_back_to_the_default(home: Path, seeded_cache: Path) -> None:
    """Catches the default stored as a value, which would keep the row marked."""
    (home / "settings.json").write_text('{"max_years_back": 10, "max_revisions": 5}')

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "max_years_back")
        assert screen.row_text("max_years_back").split()[-2:] == ["10", "changed"]
        await pilot.press("d")
        await pilot.pause()
        assert screen.row_text("max_years_back").split()[-1] == "15"

    on_settings(seeded_cache, scenario)
    assert saved(home) == {"max_revisions": 5}


def test_a_refused_reset_says_why(home: Path, seeded_cache: Path) -> None:
    """Catches ``d`` doing nothing without a word, or a traceback, when the
    default would not agree with the threshold that stays."""
    text = '{"thresholds": {"generate_at": 0.5, "skip_below": 0.4}}'
    (home / "settings.json").write_text(text)

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "thresholds.skip_below")
        await pilot.press("d")
        await pilot.pause()
        assert "must not be below" in screen.help_text()
        assert "40%" in screen.row_text("thresholds.skip_below")
        await pilot.press("up")
        assert "must not be below" not in screen.help_text()

    on_settings(seeded_cache, scenario)
    assert (home / "settings.json").read_text() == text


@pytest.mark.parametrize(
    ("variable", "value", "name"),
    [
        ("MAX_POSITIONS", "5", "max_positions"),
        ("DEFAULT_MODE", "quick", "default_mode"),
        ("COMPOSITION_MODEL", "sonnet", "composition_model"),
        ("THRESHOLDS", '{"min_score": 60}', "thresholds.min_score"),
    ],
)
def test_a_row_set_by_the_environment_is_locked(
    variable: str,
    value: str,
    name: str,
    home: Path,
    seeded_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Catches a change that is saved and has no effect, because the
    environment is read first."""
    monkeypatch.setenv(variable, value)

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, name)
        assert f"set by {variable}" in screen.row_text(name)
        for key in ("enter", "d"):
            pilot.app.clear_notifications()
            await pilot.press(key)
            await pilot.pause()
            assert open_fields(screen) == []
            assert variable in notices(screen)

    on_settings(seeded_cache, scenario)
    assert not (home / "settings.json").exists()


def test_a_row_from_the_env_file_says_so(home: Path, seeded_cache: Path) -> None:
    """Catches a value nobody changed here with no hint where it is from."""
    (home / ".env").write_text("MAX_REVISIONS=9\n")

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        assert screen.row_text("max_revisions").split()[-2:] == ["9", ".env"]
        assert ".env" not in screen.row_text("max_positions")

    on_settings(seeded_cache, scenario)


def test_keys_typed_into_a_field_are_text(home: Path, seeded_cache: Path) -> None:
    """Review Focus 2. Catches a folder name that moves the cursor or resets
    the row, and arrows that leave an open field behind."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await pilot.press("enter", "ctrl+a", "ctrl+k", *"jkds", "down", "up", "down")
        (field,) = open_fields(screen)
        assert field.value == "jkds"
        assert screen.row_text("out_dir").startswith("▸")
        assert field.has_focus

    on_settings(seeded_cache, scenario)


def test_j_and_k_move_and_stop_at_the_ends(home: Path, seeded_cache: Path) -> None:
    """Catches an index that runs off the list, or wraps past its start."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await pilot.press("k")
        assert screen.row_text("out_dir").startswith("▸")
        await pilot.press("j")
        assert screen.row_text("default_mode").startswith("▸")
        assert not screen.row_text("out_dir").startswith("▸")
        await pilot.press(*["j"] * 20)
        assert screen.row_text(OFFERED[-1]).startswith("▸")

    on_settings(seeded_cache, scenario)


def test_the_help_follows_the_cursor(home: Path, seeded_cache: Path) -> None:
    """Catches help for another row, and the cost line missing where a change
    can spend the subscription or shown where it cannot."""
    warned = []

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        for name in OFFERED:
            if "which uses your Claude subscription" in screen.help_text():
                warned.append(name)
            if name == "max_years_back":
                assert "1 to 50, default 15." in screen.help_text()
                assert "Common: 10 focused · 15 normal · 20+ long career" in screen.help_text()
            await pilot.press("down")

    on_settings(seeded_cache, scenario)
    assert warned == [
        "max_years_back",
        "max_positions",
        "min_projects",
        "extraction_model",
        "judgment_model",
        "composition_model",
    ]


def test_the_warning_names_who_is_billed(
    home: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the subscription named to someone who pays per call, on the
    model rows or on the older ones that show the same line."""
    monkeypatch.setenv("MODEL_BACKEND", "api")

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        for name in ("max_years_back", "composition_model"):
            screen.select(name)
            assert "which is billed to your API key." in screen.help_text()
            assert "subscription" not in screen.help_text()

    on_settings(seeded_cache, scenario)


def test_enter_steps_through_the_models_and_saves(home: Path, seeded_cache: Path) -> None:
    """Catches a text field for a choice of three, and a step that changes the
    row and not the file."""
    steps = []

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "extraction_model")
        assert "opus" in screen.row_text("extraction_model").split()
        for _ in range(3):
            await pilot.press("enter")
            await pilot.pause()
            assert open_fields(screen) == []
            word = saved(home)["extraction_model"]
            assert screen.row_text("extraction_model").split()[-2:] == [word, "changed"]
            steps.append(word)

    on_settings(seeded_cache, scenario)
    assert steps == ["haiku", "sonnet", "opus"]


def test_the_help_names_the_version_in_use(home: Path, seeded_cache: Path) -> None:
    """Catches help that names the default's version, whatever is chosen, and
    a version line on a row that is no model."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "judgment_model")
        assert f"default sonnet. Now: {VERSIONS['sonnet']}." in screen.help_text()
        await pilot.press("enter")
        await pilot.pause()
        assert f"default sonnet. Now: {VERSIONS['opus']}." in screen.help_text()
        screen.select("max_revisions")
        assert "Now:" not in screen.help_text()

    on_settings(seeded_cache, scenario)


def test_an_exact_name_from_env_is_shown_and_comes_back(home: Path, seeded_cache: Path) -> None:
    """Catches an exact name shown as the nearest word, and one lost for good
    once the row was changed: ``d`` must bring it back."""
    (home / ".env").write_text("COMPOSITION_MODEL=claude-opus-9\n")

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "composition_model")
        assert screen.row_text("composition_model").split()[-2:] == ["claude-opus-9", ".env"]
        assert "Now: claude-opus-9." in screen.help_text()
        await pilot.press("enter")
        await pilot.pause()
        assert screen.row_text("composition_model").split()[-2:] == ["haiku", "changed"]
        await pilot.press("d")
        await pilot.pause()
        assert screen.row_text("composition_model").split()[-2:] == ["claude-opus-9", ".env"]

    on_settings(seeded_cache, scenario)
    assert saved(home) == {}


def test_opening_the_tab_does_not_save_an_exact_name(home: Path, seeded_cache: Path) -> None:
    """Catches a screen that turns what it cannot step to into a word of its
    own and saves it on a visit."""
    (home / ".env").write_text("COMPOSITION_MODEL=claude-opus-9\n")

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "composition_model")
        await pilot.press("down", "4", "1")
        await pilot.pause()

    on_settings(seeded_cache, scenario)
    assert not (home / "settings.json").exists()


def test_a_folder_outside_the_home_warns(home: Path, seeded_cache: Path, tmp_path: Path) -> None:
    """Catches finished CVs moved to a shared folder with nothing said: the
    home is private and another folder may not be."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        assert "readable by other accounts" not in screen.help_text()
        await pilot.press("enter")
        await retype(pilot, str(tmp_path / "CVs"))
        assert "readable by other accounts" in screen.help_text()
        await pilot.press("down")
        assert "readable by other accounts" not in screen.help_text()

    on_settings(seeded_cache, scenario)


def test_a_failed_save_says_so(
    home: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a full disk closing the app, or the new value shown as if it
    were kept."""

    def full_disk(values: object) -> None:
        raise OSError("No space left on device")

    monkeypatch.setattr(preferences, "write_saved", full_disk)

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, "max_years_back")
        await pilot.press("enter")
        await retype(pilot, "10")
        assert "No space left on device" in notices(screen)
        assert screen.row_text("max_years_back").split()[-1] == "15"

    on_settings(seeded_cache, scenario)


def test_a_path_with_brackets_is_shown_as_typed(home: Path, seeded_cache: Path) -> None:
    """Catches the path read as markup: part of it would vanish, or the app
    would close."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await pilot.press("enter")
        await retype(pilot, "/tmp/[b]CVs")
        assert "/tmp/[b]CVs" in screen.row_text("out_dir")

    on_settings(seeded_cache, scenario)


def test_the_screen_opens_on_what_the_file_says_now(
    home: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the value the app started with shown beside "changed": after an
    edit in another window, the screen and the CLI would disagree. The app is
    told too, so what is shown is what is used."""
    harness = Harness(seeded_cache)
    told = listen(monkeypatch)

    async def run() -> None:
        async with harness.app.run_test() as pilot:
            (home / "settings.json").write_text('{"max_years_back": 10}')
            await pilot.press("1")
            await pilot.pause()
            screen = harness.app.screen
            assert isinstance(screen, SettingsScreen)
            assert screen.row_text("max_years_back").split()[-2:] == ["10", "changed"]

    drive(run)
    assert told == [10]


def test_a_file_broken_while_the_app_is_open_is_reported(home: Path, seeded_cache: Path) -> None:
    """Catches ``1`` closing the app with a traceback, or an edit that replaces
    the broken file."""
    harness = Harness(seeded_cache)

    async def run() -> None:
        async with harness.app.run_test() as pilot:
            (home / "settings.json").write_text("{")
            await pilot.press("1")
            await pilot.pause()
            screen = harness.app.screen
            assert isinstance(screen, SettingsScreen)
            assert "fix or delete the file" in screen.help_text()
            await go_to(pilot, "max_years_back")
            await pilot.press("enter")
            await retype(pilot, "10")
            assert "fix or delete the file" in screen.help_text()

    drive(run)
    assert (home / "settings.json").read_text() == "{"


def test_the_last_row_is_reached_on_a_small_terminal(home: Path, seeded_cache: Path) -> None:
    """Catches a list that does not scroll: the thresholds would be edited
    below the edge of an ordinary 80 by 24 window."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await go_to(pilot, OFFERED[-1])
        await pilot.pause()
        row = screen.row(OFFERED[-1])
        assert screen.query_one("#rows").region.contains_region(row.region)
        assert row.region.height == 1
        help_panel = screen.query_one("#help").region
        assert screen.region.contains_region(help_panel)
        assert screen.region.contains_region(screen.query_one("#keys").region)

    on_settings(seeded_cache, scenario, size=(80, 24))


@pytest.mark.parametrize("backend", ["claude-code", "api"])
def test_every_row_keeps_its_place_on_a_small_terminal(
    backend: str, home: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the long help of a model row taking the list's lines: at 80 by 24 the
    row being changed was off the screen, and the keys were cut off. And a scroll done
    before the longer help has made the list shorter."""
    monkeypatch.setenv("MODEL_BACKEND", backend)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("OUT_DIR", "/CVs" * 20)  # long enough to wrap, so the list must scroll
    hidden = []

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        for name in OFFERED:
            inside = screen.query_one("#rows").region.contains_region(screen.row(name).region)
            keys = screen.region.contains_region(screen.query_one("#keys").region)
            if not (inside and keys and screen.row_text(name).startswith("▸")):
                hidden.append(name)
            await pilot.press("down")
            await pilot.pause()

    on_settings(seeded_cache, scenario, size=(80, 24))
    assert hidden == []


def test_a_click_selects_a_row(home: Path, seeded_cache: Path) -> None:
    """Catches a list that ignores the mouse, unlike every other one here."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await pilot.click(screen.row("max_positions"))
        assert screen.row_text("max_positions").startswith("▸")

    on_settings(seeded_cache, scenario)


def test_the_message_carries_the_settings(home: Path) -> None:
    """Catches a message without what the app needs to act on it."""
    settings = preferences.change("max_revisions", 3, current=preferences.load_settings())

    assert SettingsChanged(settings).settings.max_revisions == 3
