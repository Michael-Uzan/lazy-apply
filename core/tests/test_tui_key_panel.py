"""The panel over the settings while a key or ``claude`` is missing."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from textual.widgets import Input

from lazyapply_core.config import load_settings
from lazyapply_core.home import env_file
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.key_panel import GUIDE_URL, VOYAGE_URL, KeyPanel
from lazyapply_core.tui.settings_screen import SettingsScreen
from lazyapply_core.tui.tabs.names import Tab
from reload_fixtures import copy_of_example, wait_for
from start_fixtures import KEY, Machine, Voyage, everything_shown, start
from tabs_fixtures import go
from tui_fixtures import RecordingOpener, drive

FOUND = "Key found in .env. Quit with q and start lazyapply again to use it."
Scenario = Callable[[Any, SettingsScreen], Awaitable[None]]


@pytest.fixture
def machine(monkeypatch: pytest.MonkeyPatch) -> Machine:
    return Machine(monkeypatch)


@pytest.fixture(autouse=True)
def _voyage(monkeypatch: pytest.MonkeyPatch) -> Voyage:
    """A start with a key asks the provider for the stories."""
    return Voyage(monkeypatch)


def on_settings(
    tmp_path: Path, scenario: Scenario, size: tuple[int, int] = (160, 50)
) -> RecordingOpener:
    """Run ``scenario`` on the Settings tab of an app over the real clients."""
    opener = RecordingOpener()
    app = LazyApplyApp(start(load_settings(copy_of_example(tmp_path), tmp_path / "c"), opener))

    async def run() -> None:
        async with app.run_test(size=size, notifications=True) as pilot:
            await go(pilot, Tab.SETTINGS)
            screen = app.tabs[Tab.SETTINGS]
            assert isinstance(screen, SettingsScreen)
            await scenario(pilot, screen)

    drive(run)

    return opener


def panel(screen: SettingsScreen) -> str:
    """The panel's text, empty while it is not shown."""
    widget = screen.query_one(KeyPanel)

    return str(widget.render()) if widget.display else ""


def bar(pilot: Any) -> str:
    return everything_shown(pilot.app)


def test_the_steps_are_the_specs_and_name_the_real_file(machine: Machine, tmp_path: Path) -> None:
    """Catches ``~/LazyApply/.env`` typed into the text: with the home moved, the user would
    put the key in a file nothing reads."""

    async def scenario(pilot: Any, screen: SettingsScreen) -> None:
        assert panel(screen) == (
            "✗ Voyage key missing. It lets Lazy Apply search your stories by meaning.\n"
            "\n"
            "  1  Sign up or log in at dashboard.voyageai.com            w opens it\n"
            '  2  Open API keys and press "Create new secret key"\n'
            f"  3  Paste the key into {env_file()} after VOYAGE_API_KEY=\n"
            "  4  Quit with q and start lazyapply again\n"
            "\n"
            "   Press g or click here: the key guide, with pictures ↗ "
        )

    on_settings(tmp_path, scenario)


@pytest.mark.parametrize("size", [(160, 40), (80, 24)])
def test_the_panel_leaves_room_for_the_tabs_and_the_settings(
    machine: Machine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    size: tuple[int, int],
) -> None:
    """Catches a panel that pushes the tab bar off a small terminal, or leaves the settings
    under it an empty frame."""
    monkeypatch.setenv("HOME", str(env_file().parent.parent))  # shown as ~/LazyApply, as it is

    async def scenario(pilot: Any, screen: SettingsScreen) -> None:
        assert panel(screen)
        assert screen.max_scroll_y == 0
        assert screen.query_one("#rows").scrollable_content_region.height >= 2

    on_settings(tmp_path, scenario, size)


def test_nothing_missing_shows_no_panel_and_opens_no_page(machine: Machine, tmp_path: Path) -> None:
    """Catches a new user's message met by an owner with a finished profile, and ``w`` or
    ``g`` opening a browser from a screen that does not name them."""
    machine.key()

    async def scenario(pilot: Any, screen: SettingsScreen) -> None:
        assert panel(screen) == ""
        await pilot.press("w", "g")

    assert on_settings(tmp_path, scenario).calls == []


def test_w_and_g_open_the_two_pages(machine: Machine, tmp_path: Path) -> None:
    """Catches the two addresses swapped, and a key the panel names and nothing answers."""

    async def scenario(pilot: Any, screen: SettingsScreen) -> None:
        await pilot.press("w", "g")

    calls = on_settings(tmp_path, scenario).calls
    assert calls == [("url", VOYAGE_URL), ("url", GUIDE_URL)]


def test_the_guide_opens_with_a_click_too(machine: Machine, tmp_path: Path) -> None:
    """Catches a line that says "click here" and does nothing, or opens the wrong page."""

    async def scenario(pilot: Any, screen: SettingsScreen) -> None:
        bottom = screen.query_one(KeyPanel).content_region
        await pilot.click(offset=(bottom.x + 10, bottom.bottom - 1))
        await pilot.pause()

    assert on_settings(tmp_path, scenario).calls == [("url", GUIDE_URL)]


def test_in_an_open_field_they_are_letters(machine: Machine, tmp_path: Path) -> None:
    """Catches a folder called ``wages`` opening a browser while it is typed."""

    async def scenario(pilot: Any, screen: SettingsScreen) -> None:
        await pilot.press("enter")
        await pilot.pause()
        box = screen.focused
        assert isinstance(box, Input)
        await pilot.press("end", "w", "g")
        assert box.value.endswith("wg")

    assert on_settings(tmp_path, scenario).calls == []


def test_claude_missing_is_said_and_found_without_a_restart(
    machine: Machine, tmp_path: Path
) -> None:
    """Catches a user who installs Claude Code, comes back to the tab, and is told again to
    install it. The key steps are not shown for it, so ``w`` has nothing to open."""
    machine.key()
    machine.has_claude(False)

    async def scenario(pilot: Any, screen: SettingsScreen) -> None:
        assert panel(screen) == (
            "✗ claude: install Claude Code from https://claude.com/claude-code"
        )
        assert "no claude" in bar(pilot)
        await pilot.press("w")
        await go(pilot, Tab.INFO)
        machine.has_claude(True)
        await go(pilot, Tab.SETTINGS)
        await wait_for(pilot, lambda: panel(screen) == "", "the panel to go")
        assert "all set" in bar(pilot)

    assert on_settings(tmp_path, scenario).calls == []


def test_in_api_mode_both_keys_can_be_missing(machine: Machine, tmp_path: Path) -> None:
    """Catches a panel that stops at the first thing missing: a restart for each key."""
    machine.api_mode()
    machine.has_claude(False)  # not used in this mode, so not missing

    async def scenario(pilot: Any, screen: SettingsScreen) -> None:
        text = panel(screen)
        assert text.startswith("✗ Voyage key missing.")
        assert text.endswith(f"\n\n✗ ANTHROPIC_API_KEY: add it to {env_file()}")
        assert "claude.com" not in text

    on_settings(tmp_path, scenario)


def test_a_key_pasted_meanwhile_asks_for_a_restart(machine: Machine, tmp_path: Path) -> None:
    """Catches a panel that goes on asking for a key that is there, a tick for a key the
    running clients do not have, and the key itself on the screen."""

    async def scenario(pilot: Any, screen: SettingsScreen) -> None:
        env_file().parent.mkdir(parents=True, exist_ok=True)
        env_file().write_text(f"VOYAGE_API_KEY={KEY}\n")
        await go(pilot, Tab.INFO)
        await go(pilot, Tab.SETTINGS)
        assert panel(screen) == f"✗ {FOUND}"
        assert "no Voyage key" in bar(pilot)
        assert KEY not in bar(pilot)

    on_settings(tmp_path, scenario)
