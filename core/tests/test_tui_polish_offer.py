"""What offers the polish on the evidence tab: the box, the keys line and the marks' legend."""

from __future__ import annotations

from pathlib import Path

from textual.pilot import Pilot
from textual.widgets import Static

from evidence_fixtures import pick, titles
from lazyapply_core.tui.profile.polish_screen import PolishScreen
from lazyapply_core.tui.profile.screen import KEYS_EVIDENCE, ProfileScreen
from polish_fixtures import BOX, DASHBOARD, northwind, until
from profile_fixtures import on_profile, shown

WHY = (
    "Turns your notes into the clear, concrete sentences matching and CVs work best with. It "
    "asks about anything vague, and code checks that it added nothing you didn't say. Raw "
    "notes still work, but they match worse and make weaker bullets."
)
LEGEND = "✨ polished · ✎ your words only"


def test_the_box_and_the_keys_line_offer_the_polish_and_a_click_opens_it(tmp_path: Path) -> None:
    """Catches a feature nobody can find, and a box that only looks like a button."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        await pick(pilot, screen, DASHBOARD)
        assert BOX in shown(screen)
        assert "p polish   u my words" in KEYS_EVIDENCE and KEYS_EVIDENCE in shown(screen)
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

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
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
