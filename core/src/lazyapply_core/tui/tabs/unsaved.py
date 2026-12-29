"""What a quit would lose, and the question it asks first.

Typing used to be guarded where it was: ``esc`` on the profile screen asked before it closed. A
tab is never closed, so the only way to lose typing is to leave the app, and that can be done from
a tab that is not the one with the typing. So the question names the places.

A draft nobody touched does not count: the model can write another. An answer typed on the polish
screen does, though the form under it is clean, because it is nowhere else yet.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.facts_screen import FactsScreen
from lazyapply_core.tui.profile.polish_screen import PolishScreen
from lazyapply_core.tui.tabs.names import Tab

QUIT_QUESTION = "Quit without saving? Unsaved typing: {where}."


def unsaved(
    facts: FactsScreen, evidence: EvidenceScreen, polish: PolishScreen | None
) -> dict[Tab, str]:
    """Each tab with typing that is not saved, and how the question names it."""
    places: dict[Tab, str] = {}
    if facts.dirty():
        places[Tab.FACTS] = Tab.FACTS.label
    if polish is not None and polish.dirty():
        places[Tab.EVIDENCE] = f'{Tab.EVIDENCE.label} ("{polish.title_of_story}")'
    elif evidence.dirty():
        places[Tab.EVIDENCE] = f"{Tab.EVIDENCE.label} ({evidence.story_name()})"

    return places


def quit_question(places: Mapping[Tab, str]) -> str:
    return QUIT_QUESTION.format(where=", ".join(places.values()))
