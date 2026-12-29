"""Driving ``p`` and ``u`` from the evidence tab, shared by their pilot tests. Imported by bare
module name."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

from textual.pilot import Pilot

from evidence_fixtures import pick, titles
from lazyapply_core.stories.file import Story, read_story_file
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.evidence_tab import EvidenceTab
from lazyapply_core.tui.profile.polish_screen import PolishScreen

DASHBOARD = "Real-time trading dashboard"
BOX = "✨ Polish with AI: recommended (press p)"


async def until(pilot: Pilot[None], ready: Callable[[], bool]) -> None:
    for _ in range(300):
        await pilot.pause()
        if ready():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("timed out")


async def open_polish(pilot: Pilot[None]) -> PolishScreen:
    pilot.app.screen.set_focus(None)
    await pilot.press("p")
    await until(pilot, lambda: isinstance(pilot.app.screen, PolishScreen))
    screen = pilot.app.screen
    assert isinstance(screen, PolishScreen)
    await until(pilot, lambda: not screen.busy)

    return screen


async def back(pilot: Pilot[None], *keys: str) -> None:
    await pilot.press(*keys)
    await until(pilot, lambda: isinstance(pilot.app.screen, EvidenceScreen))
    await pilot.pause()


async def open_story(pilot: Pilot[None], screen: EvidenceScreen, title: str) -> EvidenceTab:
    """Reread the folder, then pick ``title``."""
    await pilot.press("ctrl+r")
    await pilot.pause()

    return await pick(pilot, screen, title)


def northwind(profile_path: Path) -> Path:
    return profile_path.parent / "evidence" / "northwind.md"


def story_of(file: Path, title: str) -> Story:
    return next(story for story in read_story_file(file).stories if story.title == title)


def row_of(screen: EvidenceScreen, title: str) -> str:
    return next(row for row in titles(screen) if title in row)
