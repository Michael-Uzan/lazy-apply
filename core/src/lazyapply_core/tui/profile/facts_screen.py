"""The Facts tab: every hard fact in ``profile.json``, in one form.

``facts_pane`` owns the form, the file and the save. The screen gives it keys.
"""

from __future__ import annotations

from typing import ClassVar

from lazyapply_core.tui.profile.facts_pane import FactsPane
from lazyapply_core.tui.profile.tab_screen import SAVED, ProfileTab
from lazyapply_core.tui.tabs.names import Tab


class FactsScreen(ProfileTab):
    TAB = Tab.FACTS
    KEYS: ClassVar[str] = (
        "0-5 tabs   ctrl+s save   o open file   ctrl+r reload   esc leave a field   q quit"
    )

    def make_pane(self) -> FactsPane:
        return FactsPane(lambda: self._session, id="facts")

    @property
    def pane(self) -> FactsPane:
        return self.query_one(FactsPane)

    def action_open(self) -> None:
        self._session.opener.open(self._session.settings.profile_path)

    def on_facts_pane_written(self, event: FactsPane.Written) -> None:
        """The facts were saved, maybe with evidence files."""
        event.stop()
        self.announce(SAVED)
