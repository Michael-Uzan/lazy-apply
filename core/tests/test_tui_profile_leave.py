"""Leaving the profile screen: typing is not dropped without a question."""

from __future__ import annotations

from pathlib import Path

from textual.pilot import Pilot

from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile.screen import ProfileScreen
from profile_fixtures import field, on_profile


def test_esc_on_a_clean_form_leaves_at_once(tmp_path: Path) -> None:
    """Catches a confirm asked of every exit: a form nobody touched has nothing
    to lose, and a question each time teaches the owner to answer without reading."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        await pilot.press("escape")
        await pilot.pause()
        assert pilot.app.screen is not screen
        assert not isinstance(pilot.app.screen, Confirm)

    on_profile(tmp_path, scenario)


def test_esc_with_unsaved_typing_asks_and_yes_leaves(tmp_path: Path) -> None:
    """Catches an esc that drops typed text silently, and a confirm whose yes
    does not actually leave."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-headline").value = "Typed and unsaved"
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(pilot.app.screen, Confirm)
        await pilot.press("y")
        await pilot.pause()
        assert pilot.app.screen is not screen
        assert not isinstance(pilot.app.screen, Confirm)

    on_profile(tmp_path, scenario)


def test_esc_with_unsaved_typing_and_no_stays_with_the_typing(tmp_path: Path) -> None:
    """Catches a confirm whose no still leaves, or one that clears the form on
    the way back: the typing is the thing being protected."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-headline").value = "Typed and unsaved"
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(pilot.app.screen, Confirm)
        await pilot.press("n")
        await pilot.pause()
        assert pilot.app.screen is screen
        assert field(screen, "f-headline").value == "Typed and unsaved"

    on_profile(tmp_path, scenario)
