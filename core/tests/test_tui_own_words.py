"""``u`` on the evidence tab: back from a polish to the owner's own words."""

from __future__ import annotations

from pathlib import Path

from textual.pilot import Pilot
from textual.widgets import Static, TextArea

from evidence_fixtures import DRAFT, TITLE, add_polished, pick
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile.evidence_menu import OWN_MARK
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.polish_flow import ALREADY_OWN
from polish_fixtures import BOX, DASHBOARD, back, northwind, open_story, row_of, story_of
from profile_fixtures import SAVED, back_from_editor, on_profile, shown


def test_a_refused_u_is_still_said_after_the_form_follows_the_file(tmp_path: Path) -> None:
    """Catches a refusal put on the status line and then wiped by the redraw that follows
    the outside edit: nothing is written and the owner is told nothing."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = add_polished(path)
        await open_story(pilot, screen, TITLE)
        screen.set_focus(None)
        await pilot.press("u")
        await pilot.pause()
        file.write_text(file.read_text() + "\nedited elsewhere\n")
        edited = file.read_bytes()
        await back(pilot, "y")
        await back_from_editor(pilot)
        status = str(screen.query_one("#ev-status", Static).render())
        assert "changed since it was opened" in status
        assert file.read_bytes() == edited

    on_profile(tmp_path, scenario, tab="evidence")


def test_u_asks_and_then_puts_the_answers_back(tmp_path: Path) -> None:
    """Catches a ``u`` that drops the polish without asking, keeps the mark or the
    draft, or leaves the write to a later ctrl+s."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        file = add_polished(path)
        tab = await open_story(pilot, screen, TITLE)
        screen.set_focus(None)
        before = file.read_bytes()
        await pilot.press("u")
        await pilot.pause()
        assert isinstance(pilot.app.screen, Confirm)
        await back(pilot, "n")
        assert file.read_bytes() == before
        tab.query_one("#e-field-5", TextArea).text = "typed just now"
        screen.set_focus(None)
        await pilot.press("u")
        await pilot.pause()
        await back(pilot, "y")
        story = story_of(file, TITLE)
        assert story.paragraph.startswith("every team built its own buttons")
        assert "typed just now" in story.paragraph and DRAFT not in file.read_text()
        assert "polished:" not in file.read_text()
        assert row_of(screen, TITLE).startswith(OWN_MARK)
        assert SAVED in shown(screen) and "changed outside" not in shown(screen)
        assert not tab.dirty()
        assert BOX in shown(screen)

    on_profile(tmp_path, scenario, tab="evidence")


def test_u_on_a_story_in_own_words_only_says_so(tmp_path: Path) -> None:
    """Catches a ``u`` that rewrites a hand-written story that was never polished."""

    async def scenario(pilot: Pilot[None], screen: EvidenceScreen, path: Path) -> None:
        before = northwind(path).read_bytes()
        screen.set_focus(None)
        await pilot.press("p")
        await pilot.pause()
        assert "pick a story on the left" in shown(screen)
        await pick(pilot, screen, DASHBOARD)
        screen.set_focus(None)
        await pilot.press("u")
        await pilot.pause()
        assert pilot.app.screen is screen and ALREADY_OWN in shown(screen)
        assert northwind(path).read_bytes() == before

    on_profile(tmp_path, scenario, tab="evidence")
