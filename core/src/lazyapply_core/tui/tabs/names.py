"""The six tabs, in the order of their keys.

The number is the key that opens the tab and the first thing on its cell, so both are read from
one place: the order here. Settings, Facts and Evidence are *steps*, which can be finished; Info
is 0 and stands apart because it is not part of the work.
"""

from __future__ import annotations

from enum import StrEnum


class Tab(StrEnum):
    INFO = "info"
    SETTINGS = "settings"
    FACTS = "facts"
    EVIDENCE = "evidence"
    DASHBOARD = "dashboard"
    REVIEW = "review"

    @property
    def number(self) -> int:
        """The key that opens it."""
        return list(Tab).index(self)

    @property
    def label(self) -> str:
        return self.value.capitalize()


STEPS = (Tab.SETTINGS, Tab.FACTS, Tab.EVIDENCE)
"""What must be finished before a posting can be pasted, in the order of the work."""
