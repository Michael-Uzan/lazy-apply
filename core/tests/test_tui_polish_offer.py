"""What offers the polish on the evidence tab: the box, the keys line and the marks' legend."""

from __future__ import annotations

from pathlib import Path

from textual.pilot import Pilot
from textual.widgets import Static, TextArea

from evidence_fixtures import TITLE, add_templated, pick, titles
from lazyapply_core.stories.file import read_story_file, save_story
from lazyapply_core.stories.polished import accept
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.polish_screen import PolishScreen
from polish_fixtures import (
    BOX,
    DASHBOARD,
    back,
    northwind,
    open_polish,
    open_story,
    story_of,
    until,
)
from profile_fixtures import on_profile, shown

WHY = (
    "Turns your notes into the clear, concrete sentences matching and CVs work best with. It "
    "asks about anything vague, and code checks that it added nothing you didn't say. Raw "
    "notes still work, but they match worse and make weaker bullets."
)
LEGEND = "✨ polished · ✎ your words only"


def test_the_box_and_the_keys_line_offer_the_polish_and_a_click_opens_it(tmp_path: Path) -> None:
    """Catches a feature nobody can find, and a box that only looks like a button."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        await pick(pilot, screen, DASHBOARD)
        assert BOX in shown(screen)
        assert "← u my words  p polish →" in EvidenceScreen.KEYS and EvidenceScreen.KEYS in shown(
            screen
        )
        assert "your own words, then p." in shown(screen)
        screen.query_one("#e-polish").scroll_visible(animate=False)
        await pilot.pause()
        box = screen.query_one("#e-polish", Static)
        assert f"{BOX}\n{WHY}" in str(box.render())
        await pilot.click("#e-polish", offset=(5, box.region.height - 2))
        await until(pilot, lambda: isinstance(pilot.app.screen, PolishScreen))

    on_profile(tmp_path, scenario, tab="evidence")


def test_the_marks_are_explained_under_a_list_too_long_for_the_screen(tmp_path: Path) -> None:
    """Catches a legend that is a row of the list (pickable, and scrolled out of sight) or
    one pushed off the screen by the rows above it."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = northwind(path)
        more = "".join(f"\n## Story {i}\n\nDid thing {i}.\n" for i in range(80))
        file.write_text(file.read_text() + more)
        await pilot.press("ctrl+r")
        await pilot.pause()
        legend = screen.query_one("#ev-legend", Static)
        assert str(legend.render()) == LEGEND
        assert not any("your words only" in row for row in titles(screen))
        visible = "\n".join(strip.text for strip in screen._compositor.render_strips())
        assert LEGEND in visible

    on_profile(tmp_path, scenario, tab="evidence")


def test_the_form_shows_the_polished_text_above_the_answers(tmp_path: Path) -> None:
    """Catches a polish seen only by opening the file, one shown for a story that has none,
    one still showing after ``u``, and one that counts as something typed."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = add_templated(path)
        tab = await open_story(pilot, screen, TITLE)
        assert not tab.query("#e-polished")
        await open_polish(pilot)
        await back(pilot, "a")
        story = story_of(file, TITLE)
        drawn = str(tab.query_one("#e-polished", Static).render())
        assert story.paragraph in drawn and ", ".join(story.tags) in drawn
        order = [child.id for child in tab.children]
        assert order.index("e-polished") < order.index("e-field-0")
        assert not tab.dirty()
        screen.set_focus(None)
        await pilot.press("u")
        await pilot.pause()
        await back(pilot, "y")
        assert not tab.query("#e-polished")

    on_profile(tmp_path, scenario, tab="evidence")


def test_an_outdated_polish_is_still_shown_and_never_read_as_markup(tmp_path: Path) -> None:
    """Catches a text hidden once an answer changes, though matching still reads it, and
    brackets a model wrote being swallowed as a style."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = add_templated(path)
        held = read_story_file(file)
        polished = accept(story_of(file, TITLE), "Built [bold]one[/bold] library.", ("react",))
        save_story(file, polished, replacing=TITLE, expected=held.fingerprint)
        tab = await open_story(pilot, screen, TITLE)
        tab.query_one("#e-field-2", TextArea).text = "something else"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert BOX in shown(screen)
        drawn = str(tab.query_one("#e-polished", Static).render())
        assert "Built [bold]one[/bold] library." in drawn

    on_profile(tmp_path, scenario, tab="evidence")
