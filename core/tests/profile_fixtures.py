"""Builders for the Facts and Evidence tests: the screen over a copy of the example,
and helpers to read and edit the file it shows.

Shared by the ``test_tui_profile*`` files; imported by bare module name, like every
cross-file fixture here.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from textual import events
from textual.pilot import Pilot
from textual.screen import Screen
from textual.widgets import Button, Input, Static

from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.facts_screen import FactsScreen
from service_fixtures import EXAMPLE
from tui_fixtures import RecordingOpener, drive, make_session

Scenario = Callable[[Pilot[None], Any, Path], Awaitable[None]]
"""The screen is a ``FactsScreen`` or an ``EvidenceScreen``, by ``on_profile``'s ``tab``."""

SAVED = "saved, used from the next posting"


def on_profile(tmp_path: Path, scenario: Scenario, tab: str = "facts") -> RecordingOpener:
    """Run ``scenario`` on the screen, over a copy of the example in ``tmp_path``."""
    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)
    opener = RecordingOpener()
    session = make_session(tmp_path, opener=opener, data=data)
    app = LazyApplyApp(session)

    async def run() -> None:
        async with app.run_test(size=(160, 50), notifications=True) as pilot:
            screen = (EvidenceScreen if tab == "evidence" else FactsScreen)(session)
            await app.push_screen(screen)
            await pilot.pause()
            await scenario(pilot, screen, session.settings.profile_path)

    drive(run)

    return opener


def shown(screen: Screen[Any]) -> str:
    """Every static and button text on the screen, plus the notifications."""
    parts = [str(each.render()) for each in screen.query(Static)]
    parts += [str(each.label) for each in screen.query(Button)]
    parts += [note.message for note in screen.app._notifications]

    return "\n".join(parts)


def field(screen: Screen[Any], dom_id: str) -> Input:
    return screen.query_one(f"#{dom_id}", Input)


def on_disk(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text())

    return data


def edit_file(path: Path, **changes: Any) -> None:
    data = on_disk(path)
    data.update(changes)
    path.write_text(json.dumps(data, indent=2) + "\n")


async def back_from_editor(pilot: Pilot[None]) -> None:
    """The terminal regains focus, which is what returning from an editor looks like:
    ``o`` launches the editor without pushing a screen over this one."""
    pilot.app.post_message(events.AppBlur())
    await pilot.pause()
    pilot.app.post_message(events.AppFocus())
    await pilot.pause()


async def away_and_back(pilot: Pilot[None]) -> None:
    """Push another screen and pop it: the other way a screen resumes."""
    await pilot.app.push_screen(Screen())
    await pilot.pause()
    pilot.app.pop_screen()
    await pilot.pause()
