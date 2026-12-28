"""A field is checked when the user leaves it, not only on ctrl+s."""

from __future__ import annotations

from pathlib import Path

from textual.pilot import Pilot
from textual.widgets import Button, Static

from lazyapply_core.tui.profile.facts_tab import field_id, field_path
from lazyapply_core.tui.profile.field_flags import flag, unflag
from lazyapply_core.tui.profile.screen import ProfileScreen
from profile_fixtures import field, on_disk, on_profile, shown

START = "f-positions-1-start"
YEARS = "f-looking_for-0-years"


def _errors(screen: ProfileScreen) -> list[str]:
    return [str(each.render()) for each in screen.query(".field-error").results(Static)]


async def _leave(pilot: Pilot[None], screen: ProfileScreen, dom_id: str, to: str) -> None:
    field(screen, dom_id).focus()
    await pilot.pause()
    field(screen, to).focus()
    await pilot.pause()


def test_field_path_reads_a_dom_id_back() -> None:
    """Catches a mapping written apart from field_id: the two must round-trip,
    including a section name with an underscore and a plain top-level field."""
    assert field_path(field_id("positions", 1, "start")) == "positions.1.start"
    assert field_path(field_id("looking_for", 0, "years")) == "looking_for.0.years"
    assert field_path(field_id("email")) == "email"
    assert field_path(field_id("stack", "new")) is None
    assert field_path(field_id("hobbies")) is None
    assert field_path("del-positions-1") is None


def test_leaving_a_bad_date_flags_it_under_the_box(tmp_path: Path) -> None:
    """Catches a check that waits for ctrl+s: the owner typed a bad date, moved on,
    and saw nothing."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "2022-03 fdcvdwv wc"
        await _leave(pilot, screen, START, "f-positions-1-end")
        assert field(screen, START).has_class("bad")
        assert len(_errors(screen)) == 1
        assert "YYYY-MM" in _errors(screen)[0]

    on_profile(tmp_path, scenario)


def test_the_message_sits_directly_under_its_box(tmp_path: Path) -> None:
    """Catches a message dumped in the footer or far down the form, away from the
    field it is about."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        await _leave(pilot, screen, START, "f-positions-1-end")
        box = field(screen, START)
        message = screen.query_one(".field-error", Static)
        siblings = list(box.parent.children)  # type: ignore[union-attr]
        assert siblings[siblings.index(box) + 1] is message

    on_profile(tmp_path, scenario)


def test_typing_in_a_good_field_flags_nothing(tmp_path: Path) -> None:
    """Catches a check on every keystroke: half a date is wrong at every point
    while it is being typed."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).focus()
        await pilot.pause()
        field(screen, START).value = "2022-0"
        await pilot.pause()
        assert not field(screen, START).has_class("bad")
        assert _errors(screen) == []

    on_profile(tmp_path, scenario)


def test_fixing_a_flagged_field_clears_it_while_typing(tmp_path: Path) -> None:
    """Catches a red box that stays until the next save: once the value is right
    the error must go as it is typed."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        await _leave(pilot, screen, START, "f-positions-1-end")
        field(screen, START).focus()
        await pilot.pause()
        field(screen, START).value = "2022-03"
        await pilot.pause()
        assert not field(screen, START).has_class("bad")
        assert _errors(screen) == []

    on_profile(tmp_path, scenario)


def test_a_flagged_field_stays_flagged_while_still_wrong(tmp_path: Path) -> None:
    """Catches the re-check removing the flag on any change instead of on a valid one."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        await _leave(pilot, screen, START, "f-positions-1-end")
        field(screen, START).focus()
        await pilot.pause()
        field(screen, START).value = "marc"
        await pilot.pause()
        assert field(screen, START).has_class("bad")
        assert len(_errors(screen)) == 1

    on_profile(tmp_path, scenario)


def test_leaving_bad_years_flags_them(tmp_path: Path) -> None:
    """Catches skipping the Looking-for years box, which no regex guards."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, YEARS).value = "frfrfrfrf"
        await _leave(pilot, screen, YEARS, "f-looking_for-0-title")
        assert field(screen, YEARS).has_class("bad")
        assert _errors(screen) == ["use a whole number, such as 8"]

    on_profile(tmp_path, scenario)


def test_leaving_a_required_field_empty_is_flagged(tmp_path: Path) -> None:
    """Catches treating an empty required field as fine until save."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-name").value = ""
        await _leave(pilot, screen, "f-name", "f-headline")
        assert field(screen, "f-name").has_class("bad")
        assert _errors(screen) == ["cannot be empty"]

    on_profile(tmp_path, scenario)


def test_leaving_flags_only_the_field_left(tmp_path: Path) -> None:
    """Catches flagging every bad field in the form when one is left: the user
    has not reached the others yet."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        field(screen, YEARS).value = "many"
        await _leave(pilot, screen, START, "f-positions-1-end")
        assert field(screen, START).has_class("bad")
        assert not field(screen, YEARS).has_class("bad")

    on_profile(tmp_path, scenario)


def test_a_message_is_drawn_as_text_not_markup(tmp_path: Path) -> None:
    """Catches a flag message handed to Static as a plain string: markup would eat
    "[b]x[/b]" and print "x", and a stray bracket could crash the screen."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        flag(field(screen, "f-name"), "[b]x[/b]")
        await pilot.pause()
        assert _errors(screen) == ["[b]x[/b]"]

    on_profile(tmp_path, scenario)


def test_a_save_error_is_shown_under_its_box_and_replaces_older_flags(tmp_path: Path) -> None:
    """Catches ctrl+s leaving a blur flag behind on another field, or showing the
    message only in the footer."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, YEARS).value = "many"
        await _leave(pilot, screen, YEARS, "f-looking_for-0-title")
        field(screen, YEARS).value = "8"
        field(screen, START).value = "march"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert field(screen, START).has_class("bad")
        assert not field(screen, YEARS).has_class("bad")
        assert len(_errors(screen)) == 1

    on_profile(tmp_path, scenario)


def test_rebuilding_the_form_leaves_no_orphan_message(tmp_path: Path) -> None:
    """Catches an error Static outliving its card after add or delete: it would hang
    under the wrong box."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        await _leave(pilot, screen, START, "f-positions-1-end")
        screen.query_one("#add-links", Button).press()
        await pilot.pause()
        assert _errors(screen) == []
        assert not list(screen.query("Input.bad"))

    on_profile(tmp_path, scenario)


def test_placeholders_on_screen_hold_no_scheme(tmp_path: Path) -> None:
    """Catches the sample text in the URL boxes still reading as a link on screen."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        screen.query_one("#add-links", Button).press()
        await pilot.pause()
        box = field(screen, "f-links-3-url")
        assert box.placeholder == "e.g. linkedin.com/in/example-dana"
        assert "http" not in shown(screen).lower()

    on_profile(tmp_path, scenario)


def test_blurring_then_saving_the_same_field_keeps_border_and_message(tmp_path: Path) -> None:
    """Catches a save that schedules the old message's removal and then updates that
    same widget: the border stayed red and the sentence under it vanished."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        await _leave(pilot, screen, START, "f-positions-1-end")
        await pilot.press("ctrl+s")
        await pilot.pause()
        await pilot.pause()
        assert field(screen, START).has_class("bad")
        assert len(_errors(screen)) == 1

    on_profile(tmp_path, scenario)


def test_the_terminal_losing_focus_flags_nothing(tmp_path: Path) -> None:
    """Catches a check on every blur: switching windows (or `o` to the editor) drops
    focus from the box mid-typing and would call half a date wrong."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).focus()
        await pilot.pause()
        field(screen, START).value = "2022-0"
        pilot.app.app_focus = False
        await pilot.pause()
        await pilot.pause()
        assert not field(screen, START).has_class("bad")
        assert _errors(screen) == []

    on_profile(tmp_path, scenario)


def test_fixing_the_field_a_save_named_clears_the_status_line(tmp_path: Path) -> None:
    """Catches a footer that keeps "Positions 2 · From: ..." after the box is fixed
    and its red border is gone."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert "Positions 2 · From" in str(screen.query_one("#status", Static).render())
        field(screen, START).value = "2022-03"
        await pilot.pause()
        assert str(screen.query_one("#status", Static).render()) == ""

    on_profile(tmp_path, scenario)


def test_a_status_line_about_something_else_is_left_alone(tmp_path: Path) -> None:
    """Catches clearing the footer on any fixed field: a save error about From must
    survive Years being flagged by leaving it and then fixed."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        await pilot.press("ctrl+s")
        await pilot.pause()
        field(screen, YEARS).value = "many"
        await _leave(pilot, screen, YEARS, "f-looking_for-0-title")
        assert field(screen, YEARS).has_class("bad")
        field(screen, YEARS).value = "8"
        await pilot.pause()
        assert not field(screen, YEARS).has_class("bad")
        assert "Positions 2 · From" in str(screen.query_one("#status", Static).render())

    on_profile(tmp_path, scenario)


def test_unflag_then_flag_again_keeps_border_and_message(tmp_path: Path) -> None:
    """Catches an unflag that only schedules its removal: a flag straight after
    updates the doomed message and leaves a red border with no sentence."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        box = field(screen, "f-name")
        flag(box, "first")
        await pilot.pause()
        await unflag(box)
        flag(box, "again")
        await pilot.pause()
        assert box.has_class("bad")
        assert _errors(screen) == ["again"]

    on_profile(tmp_path, scenario)


def test_deleting_a_card_clears_a_save_error_in_the_status_line(tmp_path: Path) -> None:
    """Catches a footer still naming the deleted card's field, with nothing flagged."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        await pilot.press("ctrl+s")
        await pilot.pause()
        screen.query_one("#del-positions-1", Button).press()
        await pilot.pause()
        assert str(screen.query_one("#status", Static).render()) == ""

    on_profile(tmp_path, scenario)


def test_deleting_an_earlier_card_clears_it_too(tmp_path: Path) -> None:
    """Catches relying on the fixed field's path to clear the line: deleting card 1
    shifts "positions.1.start" onto another box, so the path never matches again."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        await pilot.press("ctrl+s")
        await pilot.pause()
        screen.query_one("#del-positions-0", Button).press()
        await pilot.pause()
        assert str(screen.query_one("#status", Static).render()) == ""

    on_profile(tmp_path, scenario)


def test_adding_a_card_clears_a_save_error_in_the_status_line(tmp_path: Path) -> None:
    """Catches clearing only on delete: any rebuild drops the red border, so the
    footer's sentence has nothing left to point at."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, START).value = "march"
        await pilot.press("ctrl+s")
        await pilot.pause()
        screen.query_one("#add-links", Button).press()
        await pilot.pause()
        assert str(screen.query_one("#status", Static).render()) == ""

    on_profile(tmp_path, scenario)


def test_a_bare_address_is_saved_with_https_and_shown_so(tmp_path: Path) -> None:
    """Catches a save that accepts the bare address but leaves it bare in the box (the
    owner would not see what was written), or writes it bare to the file."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-links-0-url").value = "example.com/me"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert field(screen, "f-links-0-url").value == "https://example.com/me"
        assert on_disk(path)["links"][0]["url"] == "https://example.com/me"

    on_profile(tmp_path, scenario)


def test_leaving_a_bare_address_flags_nothing(tmp_path: Path) -> None:
    """Catches the blur check judging the text as typed instead of as the save would
    read it: the address the box invites would turn red."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        field(screen, "f-links-0-url").value = "example.com/me"
        await _leave(pilot, screen, "f-links-0-url", "f-links-0-label")
        assert not field(screen, "f-links-0-url").has_class("bad")
        assert _errors(screen) == []

    on_profile(tmp_path, scenario)
