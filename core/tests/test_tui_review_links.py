"""``enter`` or a click on a line of the CV opens its link, or asks which."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from textual.widgets import OptionList

from lazyapply_core.tui.review.terms import TermPicker
from profile_fixtures import shown
from reload_fixtures import copy_of_example
from review_fixtures import Harness
from tui_fixtures import drive

NORTHWIND = "https://www.northwindtrading.example/"


def row_with(harness: Harness, text: str) -> int:
    return next(i for i, row in enumerate(harness.screen.rows) if text in row.text)


async def opened(harness: Harness, pilot: Any, text: str) -> None:
    """The review screen, with the cursor on the line holding ``text``."""
    await harness.app.push_screen(harness.screen)
    harness.screen.select_row(row_with(harness, text))
    await pilot.pause()


def test_enter_opens_the_only_link_of_a_line(seeded_cache: Path) -> None:
    """Catches ``enter`` that asks when there is nothing to choose, or does nothing."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await opened(harness, pilot, "Northwind Trading")
            await pilot.press("enter")
            await pilot.pause()

    drive(scenario)
    assert harness.opener.calls == [("url", NORTHWIND)]


def test_a_click_opens_it_too(seeded_cache: Path) -> None:
    """Catches a click that only moves the cursor, or one that opens the link of the line
    selected before it."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            await opened(harness, pilot, "Dana Levi")
            cv = harness.screen.query_one("#cv", OptionList)
            index = harness.screen._option_index(row_with(harness, "Northwind Trading"))
            line = cv._index_to_line[index] - round(cv.scroll_offset.y)
            top = cv.content_region.y - cv.region.y
            await pilot.click("#cv", offset=(6, top + line))
            await pilot.pause()

    drive(scenario)
    assert harness.opener.calls == [("url", NORTHWIND)]


@pytest.mark.parametrize("text", ["Dana Levi", "Bouldering"])
def test_a_line_with_no_link_opens_nothing(seeded_cache: Path, text: str) -> None:
    """Catches ``enter`` crashing on a line with no link, or nagging about it."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(notifications=True) as pilot:
            await opened(harness, pilot, text)
            await pilot.press("enter")
            await pilot.pause()
            assert harness.app.screen is harness.screen
            assert not harness.app._notifications

    drive(scenario)
    assert harness.opener.calls == []


def test_the_contact_line_asks_which(seeded_cache: Path) -> None:
    """Catches a line with several links that opens the first, and a picker whose answer
    is taken for another link; ``esc`` must open none."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await opened(harness, pilot, "dana.levi@example.com")
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(harness.app.screen, TermPicker)
            await pilot.press("escape")
            await pilot.pause()
            assert harness.opener.calls == []
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("down", "enter")
            await pilot.pause()

    drive(scenario)
    assert harness.opener.calls == [("url", "https://github.com/example-dana")]


def test_two_links_with_one_label_are_told_apart(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a choice carried by its label: both would read ``GitHub``, and either one
    would open the first."""
    data = copy_of_example(tmp_path)
    path = data / "profile.json"
    profile = json.loads(path.read_text())
    profile["links"] = [
        {"label": "GitHub", "url": "https://github.com/example-dana"},
        {"label": "GitHub", "url": "https://github.com/example-dana-at-work"},
    ]
    path.write_text(json.dumps(profile))
    harness = Harness(seeded_cache, data=data)

    async def scenario() -> None:
        async with harness.app.run_test(size=(120, 40)) as pilot:
            await opened(harness, pilot, "dana.levi@example.com")
            await pilot.press("enter")
            await pilot.pause()
            picker = harness.app.screen
            assert isinstance(picker, TermPicker)
            listing = picker.query_one(OptionList)
            assert [str(option.prompt) for option in listing.options] == [
                "GitHub  https://github.com/example-dana",
                "GitHub  https://github.com/example-dana-at-work",
            ]
            assert listing.virtual_size.height == 2  # each address whole, on one line
            await pilot.press("down", "enter")
            await pilot.pause()

    drive(scenario)
    assert harness.opener.calls == [("url", "https://github.com/example-dana-at-work")]


def test_a_digit_opens_no_link(seeded_cache: Path) -> None:
    """Catches ``1`` left bound to a link: it is the key of a tab."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await opened(harness, pilot, "Northwind Trading")
            await pilot.press("1")
            await pilot.pause()

    drive(scenario)
    assert harness.opener.calls == []


def test_the_panel_says_what_enter_does(seeded_cache: Path) -> None:
    """Catches a panel that still names ``1-9``, or promises to open a link when ``enter``
    will ask."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await opened(harness, pilot, "Northwind Trading")
            assert "LINK (enter opens)" in shown(harness.screen)
            harness.screen.select_row(row_with(harness, "dana.levi@example.com"))
            await pilot.pause()
            assert "LINKS (enter asks which)" in shown(harness.screen)
            assert "1-9" not in shown(harness.screen)

    drive(scenario)
