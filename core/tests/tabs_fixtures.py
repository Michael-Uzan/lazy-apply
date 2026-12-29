"""Moving between the tabs, shared by their tests. Imported by bare module name."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from textual.pilot import Pilot

from dashboard_fixtures import Harness
from lazyapply_core.domain import Job
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.facts_screen import FactsScreen
from lazyapply_core.tui.review.screen import ReviewScreen
from lazyapply_core.tui.settings_screen import SettingsScreen
from lazyapply_core.tui.tabs.bar import TabBar
from lazyapply_core.tui.tabs.names import Tab
from reload_fixtures import copy_of_example
from review_fixtures import ready_job


async def go(pilot: Pilot[Any], tab: Tab) -> None:
    """By its key, as a user does; nothing may hold the focus as a field."""
    await pilot.press(str(tab.number))
    await pilot.pause()


class Tabs(Harness):
    """The app over a copy of the example, with each tab's screen by name."""

    def __init__(self, tmp_path: Path, cache: Path) -> None:
        super().__init__(cache, copy_of_example(tmp_path))
        self.profile_path = self.session.settings.profile_path

    def ready(self, positions: int | None = None) -> Job:
        """A posting with a CV, made before the app runs."""
        return ready_job(self.session, positions=positions)

    @property
    def facts(self) -> FactsScreen:
        screen = self.app.tabs[Tab.FACTS]
        assert isinstance(screen, FactsScreen)

        return screen

    @property
    def evidence(self) -> EvidenceScreen:
        screen = self.app.tabs[Tab.EVIDENCE]
        assert isinstance(screen, EvidenceScreen)

        return screen

    @property
    def review(self) -> ReviewScreen:
        screen = self.app.tabs[Tab.REVIEW]
        assert isinstance(screen, ReviewScreen)

        return screen

    @property
    def settings(self) -> SettingsScreen:
        screen = self.app.tabs[Tab.SETTINGS]
        assert isinstance(screen, SettingsScreen)

        return screen

    def bar(self) -> str:
        """The bar of the screen that shows, as plain text."""
        return self.app.screen.query_one(TabBar).plain()

    def said(self) -> list[str]:
        return [note.message for note in self.app._notifications]
