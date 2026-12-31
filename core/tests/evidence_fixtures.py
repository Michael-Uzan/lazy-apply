"""Builders shared by the evidence tab's pilot tests: a story written through the real templates
and writer, the list's row texts, and picking a row. Imported by bare module name."""

from __future__ import annotations

from pathlib import Path

from textual.pilot import Pilot
from textual.widgets import OptionList

from lazyapply_core.ingest.words import Words
from lazyapply_core.stories.file import Story, read_story_file, save_story, stamped
from lazyapply_core.stories.polished import accept
from lazyapply_core.stories.templates import render, template_by_slug
from lazyapply_core.tui.profile.evidence_list import EvidenceList
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.evidence_tab import EvidenceTab

ANSWERS = {
    "problem": "every team built its own buttons",
    "what you did": "listed every variant and built shared components",
    "tools": "react, storybook",
    "role": "I led it",
    "result": "30 variants became 6",
    "tested how": "",
}
TITLE = "Design-system rebuild"


def add_templated(profile_path: Path) -> Path:
    """A story written through the real templates and writer, appended to northwind.md."""
    path = profile_path.parent / "evidence" / "northwind.md"
    template = template_by_slug("high-impact-work")
    assert template is not None
    paragraph, tags = render(template, ANSWERS)
    story = stamped(Story(TITLE, tags, paragraph, Words(template.slug, dict(ANSWERS), "")))
    save_story(path, story, replacing=None, expected=read_story_file(path).fingerprint)

    return path


DRAFT = "Led the move from thirty hand-made buttons to six shared ones."
DRAFT_TAGS = ("design systems", "react")


def add_polished(profile_path: Path) -> Path:
    """``add_templated``'s story with ``DRAFT`` accepted over it."""
    path = add_templated(profile_path)
    read = read_story_file(path)
    story = accept(read.stories[-1], DRAFT, DRAFT_TAGS)
    save_story(path, story, replacing=TITLE, expected=read.fingerprint)

    return path


def titles(screen: EvidenceScreen) -> list[str]:
    options = screen.query_one(EvidenceList)

    return [str(options.get_option_at_index(i).prompt) for i in range(options.option_count)]


async def pick(pilot: Pilot[None], screen: EvidenceScreen, title: str) -> EvidenceTab:
    rows = screen.query_one(EvidenceList)
    index = next(i for i, text in enumerate(titles(screen)) if title in text)
    rows.highlighted = index
    rows.action_select()
    await pilot.pause()

    return screen.query_one(EvidenceTab)


async def choose(pilot: Pilot[None], label: str) -> None:
    """Pick the row of the open picker whose text holds ``label``."""
    options = pilot.app.screen.query_one("#pick-list", OptionList)
    index = next(
        i
        for i in range(options.option_count)
        if label in str(options.get_option_at_index(i).prompt)
    )
    options.highlighted = index
    options.action_select()
    await pilot.pause()
