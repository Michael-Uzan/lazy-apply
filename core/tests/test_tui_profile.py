"""The profile screen's form, cards, words and look, driven by Textual's pilot."""

from __future__ import annotations

import json
from pathlib import Path

from textual.color import Color
from textual.pilot import Pilot
from textual.widgets import Button

from lazyapply_core.compose.render.assemble import contact_items
from lazyapply_core.domain import MAX_LINKS
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.tui.profile.evidence_list import EvidenceList
from lazyapply_core.tui.profile.facts_menu import BANNER, form_from
from lazyapply_core.tui.profile.facts_tab import _preview
from lazyapply_core.tui.profile.screen import ProfileScreen
from lazyapply_core.tui.theme import PALETTE
from profile_fixtures import (
    away_and_back,
    field,
    on_disk,
    on_profile,
    shown,
)
from service_fixtures import EXAMPLE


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
    instead of from the saved profile, so a position added since stays unwarned.
    (A renamed company is not flagged: its file follows it, see test_tui_profile_sync.)"""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        flag = "no evidence file for this job yet"
        assert flag not in shown(screen)
        screen.query_one("#add-positions", Button).press()
        await pilot.pause()
        field(screen, "f-positions-2-company").value = "Brand New Traders"
        field(screen, "f-positions-2-title").value = "Engineer"
        field(screen, "f-positions-2-start").value = "2024-01"
        field(screen, "f-positions-2-end").value = "present"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert shown(screen).count(flag) == 1
        assert "Brand New Traders" in field(screen, "f-positions-2-company").value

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


def test_the_evidence_tab_lists_stories_and_reveals_the_folder(tmp_path: Path) -> None:
    """Catches an evidence tab whose `o` opens profile.json, and one that lists
    nothing: with no story picked, `o` has no file to open and must show the
    folder."""

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        await pilot.press("2")
        await pilot.pause()
        text = shown(screen)
        assert "Editing stories comes next" not in text
        options = screen.query_one(EvidenceList)
        assert any(
            "Orchid Labs" in str(options.get_option_at_index(i).prompt)
            for i in range(options.option_count)
        )
        await pilot.press("o")

    opener = on_profile(tmp_path, scenario)
    assert opener.calls == [("reveal", str(tmp_path / "data" / "evidence"))]


def test_the_status_line_is_hidden_on_the_evidence_tab(tmp_path: Path) -> None:
    """Catches a facts error line showing over a tab it says nothing about. A widget is
    hidden when anything around it is, so the whole chain is asked, not the line alone."""

    def showing(screen: ProfileScreen) -> bool:
        return all(node.display for node in screen.query_one("#status").ancestors_with_self)

    async def scenario(pilot: Pilot[None], screen: ProfileScreen, path: Path) -> None:
        await pilot.press("2")
        await pilot.pause()
        assert not showing(screen)
        await pilot.press("1")
        await pilot.pause()
        assert showing(screen)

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
