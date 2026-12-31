"""The output folder row with Finder's window, replaced by a stand-in."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from textual.pilot import Pilot
from textual.widgets import Input

from lazyapply_core.tui import folder_picker
from lazyapply_core.tui.settings_screen import SettingsScreen
from test_tui_settings import _clean_environment, home, on_settings, open_fields, saved

__all__ = ["_clean_environment", "home"]


class Window:
    """Stays open until ``answer`` is called, as the real one does."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.opened: list[Path] = []
        self._chosen: str | None = None
        self._closed = threading.Event()
        monkeypatch.setattr(folder_picker, "available", lambda: True)
        monkeypatch.setattr(folder_picker, "choose_folder", self._choose)

    def _choose(self, start: Path) -> str | None:
        self.opened.append(start)
        self._closed.wait(5)

        return self._chosen

    async def answer(self, pilot: Pilot[None], chosen: str | None) -> None:
        self._chosen = chosen
        self._closed.set()
        for _ in range(100):
            await pilot.pause(0.01)
            screen = pilot.app.screen
            if not (isinstance(screen, SettingsScreen) and screen.picking):
                return


def test_enter_opens_the_window_and_saves_the_choice(
    home: Path, seeded_cache: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a choice that is shown and not saved, or read as typed text: a
    folder with a backslash in its name must stay as it is."""
    window = Window(monkeypatch)
    chosen = str(tmp_path / "a\\b")

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await pilot.press("enter")
        assert "Finder" in screen.help_text()
        await window.answer(pilot, chosen)
        assert open_fields(screen) == []
        assert screen.row_text("out_dir").endswith("changed")

    on_settings(seeded_cache, scenario)
    assert saved(home) == {"out_dir": chosen}
    assert window.opened == [home / "out"]


def test_cancel_gives_the_field_to_type_or_drag_into(
    home: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a Mac user left with no way to type a path."""
    window = Window(monkeypatch)

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await pilot.press("enter")
        await window.answer(pilot, None)
        (field,) = open_fields(screen)
        assert field.has_focus
        assert "drag a folder" in screen.help_text()

    on_settings(seeded_cache, scenario)
    assert not (home / "settings.json").exists()


def test_choosing_the_same_folder_saves_nothing(
    home: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a look in Finder pinning today's default for good."""
    window = Window(monkeypatch)

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await pilot.press("enter")
        await window.answer(pilot, str(home / "out"))
        assert open_fields(screen) == []

    on_settings(seeded_cache, scenario)
    assert not (home / "settings.json").exists()


def test_keys_wait_while_the_window_is_open(
    home: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a second window, or a cursor moved so the choice lands elsewhere."""
    window = Window(monkeypatch)

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await pilot.press("enter", "enter", "down", "d")
        await pilot.click(screen.row("max_positions"))
        assert screen.row_text("out_dir").startswith("▸")
        await window.answer(pilot, None)

    on_settings(seeded_cache, scenario)
    assert len(window.opened) == 1


def test_esc_does_not_drop_the_answer(
    home: Path, seeded_cache: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches ``esc`` leaving Finder's window open with nobody listening: the tab is never
    closed, so the folder chosen there is still wanted. Cancel is in the window."""
    window = Window(monkeypatch)

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        await pilot.press("enter", "escape")
        assert pilot.app.screen is screen
        await window.answer(pilot, str(tmp_path / "CVs"))
        await pilot.pause(0.1)

    on_settings(seeded_cache, scenario)
    assert saved(home) == {"out_dir": str(tmp_path / "CVs")}


def test_without_finder_the_row_is_a_field_and_says_dragging_works(
    home: Path, seeded_cache: Path
) -> None:
    """Catches a hint about a window that will not come."""

    async def scenario(pilot: Pilot[None], screen: SettingsScreen) -> None:
        assert "drag a folder" in screen.help_text()
        assert "Finder" not in screen.help_text()
        await pilot.press("enter")
        assert isinstance(screen.focused, Input)

    on_settings(seeded_cache, scenario)
