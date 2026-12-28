"""The profile screen's save, conflict and reread behaviour, driven by Textual's pilot."""

from __future__ import annotations

from pathlib import Path

from textual.pilot import Pilot

from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.tui.profile.screen import ProfileScreen
from profile_fixtures import (
    SAVED,
    away_and_back,
    back_from_editor,
    edit_file,
    field,
    on_profile,
    shown,
)
from service_fixtures import EXAMPLE


def test_save_writes_the_typed_headline(tmp_path: Path) -> None:
    """Catches a save that writes the form it opened with instead of the form as
    typed, and one that forgets to say the change applies from the next posting."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-headline").value = "Staff Engineer"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert load_profile(path).headline == "Staff Engineer"
        assert SAVED in shown(screen)

    on_profile(tmp_path, scenario)


def test_two_saves_in_a_row_both_land(tmp_path: Path) -> None:
    """Catches a screen that keeps the fingerprint from when it opened, so the
    second save is refused as an outside change the screen itself made."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-headline").value = "One"
        await pilot.press("ctrl+s")
        await pilot.pause()
        field(screen, "f-headline").value = "Two"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert load_profile(path).headline == "Two"

    on_profile(tmp_path, scenario)


def test_a_bad_date_is_refused_and_named(tmp_path: Path) -> None:
    """Catches a save that writes what it can and drops the bad field, or one
    that clears the form when it refuses: the user would retype everything."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        before = path.read_bytes()
        field(screen, "f-positions-1-start").value = "march"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert path.read_bytes() == before
        assert "Positions 2 · From" in shown(screen)
        assert field(screen, "f-positions-1-start").value == "march"

    on_profile(tmp_path, scenario)


def test_a_file_changed_outside_is_not_overwritten(tmp_path: Path) -> None:
    """Catches a save that writes over an edit made in an editor after the
    screen opened, which loses the edit without a word."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        edit_file(path, headline="From the editor")
        outside = path.read_bytes()
        field(screen, "f-headline").value = "From the screen"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert path.read_bytes() == outside
        assert "reload" in shown(screen)
        assert SAVED not in shown(screen)

    on_profile(tmp_path, scenario)


def test_reload_after_a_conflict_shows_the_outside_edit(tmp_path: Path) -> None:
    """Catches a conflict message that offers a reload which does nothing, so
    the user is stuck refused by a file they cannot see."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        edit_file(path, headline="From the editor")
        field(screen, "f-headline").value = "From the screen"
        await pilot.press("ctrl+s")
        await pilot.pause()
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert field(screen, "f-headline").value == "From the editor"
        field(screen, "f-headline").value = "Now saved"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert load_profile(path).headline == "Now saved"

    on_profile(tmp_path, scenario)


def test_o_opens_profile_json_and_rereads_it_on_return(tmp_path: Path) -> None:
    """Catches an `o` that opens the file but never rereads it, so the form
    shows the old text and the next save is refused as a conflict."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        await pilot.press("o")
        edit_file(path, headline="Edited in the editor")
        await back_from_editor(pilot)
        assert field(screen, "f-headline").value == "Edited in the editor"

    opener = on_profile(tmp_path, scenario)
    assert [kind for kind, _ in opener.calls] == ["open"]
    assert opener.calls[0][1].endswith("profile.json")


def test_a_broken_file_shows_the_error_not_the_form(tmp_path: Path) -> None:
    """Catches a screen that keeps showing the last good form over a file that
    no longer loads, or one that crashes on it."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        path.write_text("{")
        await back_from_editor(pilot)
        assert "is not valid JSON" in shown(screen)
        assert "ctrl+r" in shown(screen)
        assert not screen.query("#f-headline")
        await pilot.press("o")
        path.write_text(EXAMPLE.joinpath("profile.json").read_text())
        await back_from_editor(pilot)
        assert field(screen, "f-headline").value

    opener = on_profile(tmp_path, scenario)
    assert opener.calls and opener.calls[-1][0] == "open"


def test_a_screen_resume_rereads_too(tmp_path: Path) -> None:
    """Catches dropping the screen-resume path: a screen pushed over this one
    and popped must still show an edit made meanwhile."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        edit_file(path, headline="Meanwhile")
        await away_and_back(pilot)
        assert field(screen, "f-headline").value == "Meanwhile"

    on_profile(tmp_path, scenario)


def test_unsaved_typing_is_not_dropped_by_an_outside_change(tmp_path: Path) -> None:
    """Catches a reread on return that replaces the form while it holds typing
    nobody saved. The user is told, and ctrl+r is the choice to drop it."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-headline").value = "Typed"
        edit_file(path, headline="Outside")
        await back_from_editor(pilot)
        assert field(screen, "f-headline").value == "Typed"
        assert "ctrl+r to reload and drop your typing" in shown(screen)
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert field(screen, "f-headline").value == "Outside"
        assert "drop your typing" not in shown(screen)

    on_profile(tmp_path, scenario)


def test_a_clean_form_rereads_silently_and_says_so(tmp_path: Path) -> None:
    """Catches a screen that asks about, or refuses, a reread when nothing was
    typed, and one that rereads without telling the user the form moved."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        edit_file(path, headline="Outside")
        await back_from_editor(pilot)
        assert field(screen, "f-headline").value == "Outside"
        assert "changed on disk" in shown(screen)
        assert "drop your typing" not in shown(screen)

    on_profile(tmp_path, scenario)


def test_a_form_saved_with_padding_is_clean_afterwards(tmp_path: Path) -> None:
    """Catches comparing the form to the profile with the user's padding still in
    it: after a save the form must be what the file holds, or every later
    outside edit looks like a conflict with typing that no longer exists."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-headline").value = "  Padded  "
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert field(screen, "f-headline").value == "Padded"
        edit_file(path, headline="Outside")
        await back_from_editor(pilot)
        assert field(screen, "f-headline").value == "Outside"

    on_profile(tmp_path, scenario)


def test_a_reread_clears_a_stale_error(tmp_path: Path) -> None:
    """Catches a refusal that stays over a fresh form after a reload."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-positions-1-start").value = "march"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert "Positions 2 · From" in shown(screen)
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert "Positions 2 · From" not in shown(screen)

    on_profile(tmp_path, scenario)


def test_typing_survives_an_outside_change_seen_from_the_evidence_tab(tmp_path: Path) -> None:
    """Catches a dirty check that looks for the form only while the facts tab is
    showing: on the evidence tab it finds none, treats the form as clean and
    rereads over unsaved typing."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-headline").value = "Typed"
        await pilot.press("2")
        await pilot.pause()
        edit_file(path, headline="Outside")
        await back_from_editor(pilot)
        await pilot.press("1")
        await pilot.pause()
        assert field(screen, "f-headline").value == "Typed"
        assert "ctrl+r to reload and drop your typing" in shown(screen)

    on_profile(tmp_path, scenario)
