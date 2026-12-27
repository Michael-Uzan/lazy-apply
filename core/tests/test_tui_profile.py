"""The profile screen's hard-facts tab, driven by Textual's pilot over a copy of the example."""

from __future__ import annotations

import json
import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from textual import events
from textual.color import Color
from textual.pilot import Pilot
from textual.screen import Screen
from textual.widgets import Button, Input, Static

from lazyapply_core.compose.render.assemble import contact_items
from lazyapply_core.domain import MAX_LINKS
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.profile.facts_menu import BANNER, form_from
from lazyapply_core.tui.profile.facts_tab import _preview
from lazyapply_core.tui.profile.screen import ProfileScreen
from lazyapply_core.tui.theme import PALETTE
from service_fixtures import EXAMPLE
from tui_fixtures import RecordingOpener, drive, make_session

Scenario = Callable[[Pilot[None], ProfileScreen, Path], Awaitable[None]]
SAVED = "saved, used from the next launch"


def on_profile(tmp_path: Path, scenario: Scenario, tab: str = "facts") -> RecordingOpener:
    """Run ``scenario`` on the screen, over a copy of the example in ``tmp_path``."""
    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)
    opener = RecordingOpener()
    session = make_session(tmp_path, opener=opener, data=data)
    app = LazyApplyApp(session)

    async def run() -> None:
        async with app.run_test(size=(160, 50), notifications=True) as pilot:
            screen = ProfileScreen(session, tab)  # type: ignore[arg-type]  # a test's literal
            await app.push_screen(screen)
            await pilot.pause()
            await scenario(pilot, screen, session.settings.profile_path)

    drive(run)

    return opener


def shown(screen: Screen[Any]) -> str:
    """Every static and button text on the screen, plus the notifications."""
    parts = [str(each.render()) for each in screen.query(Static)]
    parts += [str(each.label) for each in screen.query(Button)]
    parts += [note.message for note in screen.app._notifications]

    return "\n".join(parts)


def field(screen: Screen[Any], dom_id: str) -> Input:
    return screen.query_one(f"#{dom_id}", Input)


def on_disk(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text())

    return data


def edit_file(path: Path, **changes: Any) -> None:
    data = on_disk(path)
    data.update(changes)
    path.write_text(json.dumps(data, indent=2) + "\n")


async def back_from_editor(pilot: Pilot[None]) -> None:
    """The terminal regains focus, which is what returning from an editor looks like:
    ``o`` launches the editor without pushing a screen over this one."""
    pilot.app.post_message(events.AppBlur())
    await pilot.pause()
    pilot.app.post_message(events.AppFocus())
    await pilot.pause()


async def away_and_back(pilot: Pilot[None]) -> None:
    """Push another screen and pop it: the other way a screen resumes."""
    await pilot.app.push_screen(Screen())
    await pilot.pause()
    pilot.app.pop_screen()
    await pilot.pause()


def test_save_writes_the_typed_headline(tmp_path: Path) -> None:
    """Catches a save that writes the form it opened with instead of the form as
    typed, and one that forgets to say the change applies from the next launch."""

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


def test_the_link_counter_stops_at_the_cap(tmp_path: Path) -> None:
    """Catches a form that lets a sixth link be typed in, and only fails at
    save, after the user has filled it in."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        assert "3 of 5" in shown(screen)
        for _ in range(MAX_LINKS - 3):
            screen.query_one("#add-links", Button).press()
            await pilot.pause()
        assert f"{MAX_LINKS} of {MAX_LINKS}" in shown(screen)
        assert not screen.query("#add-links")
        assert "+ add link" not in shown(screen)

    on_profile(tmp_path, scenario)


def test_adding_and_deleting_keep_what_was_typed(tmp_path: Path) -> None:
    """Catches a card list rebuilt from the file on every add or delete, which
    throws away the unsaved text in every other field."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-headline").value = "Typed, not saved"
        screen.query_one("#add-positions", Button).press()
        await pilot.pause()
        assert field(screen, "f-headline").value == "Typed, not saved"
        assert field(screen, "f-positions-2-company").value == ""
        screen.query_one("#del-positions-0", Button).press()
        await pilot.pause()
        assert field(screen, "f-positions-0-company").value == "Orchid Labs"
        assert not screen.query("#f-positions-2-company")

    on_profile(tmp_path, scenario)


def test_stack_chips_add_on_enter_and_remove_on_click(tmp_path: Path) -> None:
    """Catches a stack that is only a text box (a typo cannot be removed) or a
    chip row that is not read back on save."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        box = field(screen, "f-stack-new")
        box.value = "Zig"
        box.focus()
        await pilot.press("enter")
        await pilot.pause()
        assert field(screen, "f-stack-new").value == ""
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert load_profile(path).stack[-1] == "Zig"
        screen.query_one("#rm-stack-0", Button).press()
        await pilot.pause()
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert "Zig" in load_profile(path).stack
        assert len(load_profile(path).stack) == len(load_profile(EXAMPLE / "profile.json").stack)

    on_profile(tmp_path, scenario)


def test_a_position_without_evidence_is_flagged(tmp_path: Path) -> None:
    """Catches a screen that flags nothing, or flags from the file as opened
    instead of from the saved profile, so a renamed company stays unwarned."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        flag = "no evidence file for this job yet"
        assert flag not in shown(screen)
        field(screen, "f-positions-0-company").value = "Northwind Traders"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert shown(screen).count(flag) == 1
        assert "Northwind Traders" in field(screen, "f-positions-0-company").value

    on_profile(tmp_path, scenario)


def test_profile_text_is_not_read_as_markup(tmp_path: Path) -> None:
    """Catches profile text handed to a widget as a markup string: a label like
    [b]x[/b] would vanish from the preview, and a stray bracket could crash."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        assert field(screen, "f-name").value == "[bold]Dana[/bold]"
        text = shown(screen)
        assert "[b]L[/b]" in text
        assert "[i]Zig[/i] \N{MULTIPLICATION SIGN}" in text

    def prepare(path: Path) -> None:
        data = on_disk(path)
        data["name"] = "[bold]Dana[/bold]"
        data["links"][0]["label"] = "[b]L[/b]"
        data["stack"] = [*data["stack"], "[i]Zig[/i]"]
        path.write_text(json.dumps(data))

    async def edit_then_check(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        prepare(path)
        await away_and_back(pilot)
        await scenario(pilot, screen, path)

    on_profile(tmp_path, edit_then_check)


def test_the_banner_says_no_ai(tmp_path: Path) -> None:
    """Catches a tab that drops the promise the whole screen rests on."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        text = shown(screen)
        assert BANNER[0] in text and BANNER[1] in text

    on_profile(tmp_path, scenario)


def test_the_evidence_tab_lists_files_and_reveals_the_folder(tmp_path: Path) -> None:
    """Catches an evidence tab whose `o` opens profile.json, and one that lists
    nothing: the user would not know what the folder holds."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        await pilot.press("2")
        await pilot.pause()
        text = shown(screen)
        assert "northwind.md" in text
        assert "Editing stories comes next. Press o to open the evidence folder." in text
        await pilot.press("o")

    opener = on_profile(tmp_path, scenario)
    assert opener.calls == [("reveal", str(tmp_path / "data" / "evidence"))]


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


def test_the_status_line_is_hidden_on_the_evidence_tab(tmp_path: Path) -> None:
    """Catches a facts error line showing over a tab it says nothing about."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        await pilot.press("2")
        await pilot.pause()
        assert screen.query_one("#status").display is False
        await pilot.press("1")
        await pilot.pause()
        assert screen.query_one("#status").display is True

    on_profile(tmp_path, scenario)


def test_the_header_preview_matches_the_cv_header() -> None:
    """Catches the preview's order drifting from the real header's (email, phone,
    then link labels), which would show a line the CV does not print."""
    profile = load_profile(EXAMPLE / "profile.json")
    expected = " | ".join(item.label for item in contact_items(profile))

    assert _preview(form_from(profile)) == f"Header preview: {expected}"


def test_the_banner_is_amber(tmp_path: Path) -> None:
    """Catches a no-AI banner drawn in the body colour, where the promise reads
    as one more line of text."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        colour = screen.query_one("#banner").styles.color
        assert colour is not None
        assert colour.hex.lower() == Color.parse(PALETTE["warning"]).hex.lower()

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


def test_a_placeholder_is_dimmer_than_a_value(tmp_path: Path) -> None:
    """Catches placeholders drawn in the value colour, so an empty box looks
    already filled. Checked on an Input and on the hobbies TextArea."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        def luminance(colour: Color) -> float:
            return colour.brightness

        screen.query_one("#add-positions", Button).press()
        await pilot.pause()
        blank = field(screen, "f-positions-2-company")
        placeholder = Color.from_rich_color(
            blank.get_component_rich_style("input--placeholder").color
        )
        filled = Color.from_rich_color(field(screen, "f-name").rich_style.color)
        assert luminance(placeholder) < luminance(filled) - 0.3
        area = screen.query_one("#f-hobbies")
        area_style = area.get_component_rich_style("text-area--placeholder")
        assert Color.from_rich_color(area_style.color).hex == placeholder.hex
        assert blank.placeholder == "e.g. Northwind Trading"

    on_profile(tmp_path, scenario)
