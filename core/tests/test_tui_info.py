"""The Info tab on the screen: what shows, what follows the settings, and its two keys."""

from __future__ import annotations

import re
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
from textual.widgets import Static

from dashboard_fixtures import Harness
from lazyapply_core.preferences import change
from lazyapply_core.settings_file import OFFERED
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.info.words import SAMPLE
from lazyapply_core.tui.key_panel import GUIDE_URL, key_steps
from lazyapply_core.tui.settings_screen import SettingsChanged
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.tabs.needs import Needs
from lazyapply_core.tui.theme import PALETTE
from tabs_fixtures import go
from tui_fixtures import drive

SIZE = (160, 50)


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in OFFERED:
        monkeypatch.delenv(name.partition(".")[0].upper(), raising=False)


def words(app: Any) -> str:
    """Everything the page says, with its line breaks as spaces."""
    page = app.tabs[Tab.INFO].query_one("#page")

    return " ".join(" ".join(str(each.render()) for each in page.query(Static)).split())


def test_an_open_page_follows_the_settings(seeded_cache: Path) -> None:
    """Catches a page written once at the start: it would explain the old limits until a
    restart, whether it was open or not."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.INFO)
            assert "you need 80% of the must-haves and a score of 70." in words(harness.app)
            for name, value in (("thresholds.generate_at", 0.75), ("thresholds.min_score", 65)):
                settings = change(name, value, current=harness.app.session.settings)
                harness.app.post_message(SettingsChanged(settings))
                await pilot.pause()
            assert "you need 75% of the must-haves and a score of 65." in words(harness.app)

    drive(scenario)


def test_a_page_opened_after_the_change_shows_it(seeded_cache: Path) -> None:
    """Catches news that needs the page's widgets: a tab never opened has none, so the change
    would close the app or be lost."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=SIZE) as pilot:
            settings = change("thresholds.min_score", 65, current=harness.app.session.settings)
            harness.app.post_message(SettingsChanged(settings))
            await pilot.pause()
            await go(pilot, Tab.INFO)
            assert "a score of 65." in words(harness.app)

    drive(scenario)


@pytest.mark.parametrize("has_key", [True, False])
def test_the_key_is_a_must_and_g_opens_the_pictures(seeded_cache: Path, has_key: bool) -> None:
    """Catches ``g`` tied to the missing-key panel, as on Settings: here it is on the page and
    in the key line always, so it must always answer."""
    harness = Harness(seeded_cache)
    session = (
        harness.session if has_key else replace(harness.session, needs=Needs(voyage_key=False))
    )
    app = LazyApplyApp(session)

    async def scenario() -> None:
        async with app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.INFO)
            said = words(app)
            assert "You must have a Voyage key: without it no posting can be checked." in said
            for step in key_steps():
                assert step in said
            assert "Press g or click here" in said
            assert "g key guide" in str(app.screen.query_one("#keys", Static).render())
            await pilot.press("g")

    drive(scenario)
    assert harness.opener.calls == [("url", GUIDE_URL)]


@pytest.mark.parametrize("width", [160, 80, 60])
def test_the_sample_is_never_wrapped(seeded_cache: Path, width: int) -> None:
    """Catches the box broken into pieces by a narrow terminal. From 80 columns, the usual
    size, all of it must show; under that its right side is cut."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=(width, 40)) as pilot:
            await go(pilot, Tab.INFO)
            screen = harness.app.screen
            sample = screen.query_one("#sample", Static)
            assert sample.size.height == len(SAMPLE)
            page = screen.query_one("#page")
            whole = sample.region.right <= page.scrollable_content_region.right
            assert whole is (width >= 80)
            await pilot.press("right", "right")
            await pilot.pause(0.3)
            assert page.scroll_x == 0

    drive(scenario)


def test_the_page_scrolls_to_its_end_from_the_keyboard(seeded_cache: Path) -> None:
    """Catches a page without the focus: on a small terminal everything under the steps would
    be out of reach without a mouse, and again after a visit to another tab."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=(80, 24)) as pilot:
            await go(pilot, Tab.INFO)
            page = harness.app.screen.query_one("#page")
            await pilot.press("down")
            await pilot.pause(0.3)
            assert page.scroll_y > 0
            await go(pilot, Tab.SETTINGS)
            await go(pilot, Tab.INFO)
            await pilot.press("end")
            await pilot.pause(0.5)
            assert page.scroll_y == page.max_scroll_y > 0

    drive(scenario)


def test_the_page_explains_the_tool_before_it_asks_for_a_key(seeded_cache: Path) -> None:
    """Catches the key explained before the reader knows what it is for, and the key with no part
    of its own: among the questions at the end the owner did not find it."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.INFO)
            page = harness.app.screen.query_one("#page")
            heads = [str(each.render()) for each in page.query(".head").results(Static)]
            assert heads == [
                "HOW IT WORKS",
                "THE STEPS",
                "HOW IT DECIDES",
                "CHANGING THE CV",
                "WHAT THE CV LOOKS LIKE",
                "GETTING STARTED: YOUR VOYAGE KEY",
                "QUESTIONS",
            ]

    drive(scenario)


@pytest.mark.parametrize("kind", ["step", "voyage", "question"])
def test_an_empty_line_parts_the_items(seeded_cache: Path, kind: str) -> None:
    """Catches items that touch: with texts of two and three lines, where one ends and the next
    begins could not be seen."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=(80, 40)) as pilot:
            await go(pilot, Tab.INFO)
            items = [each.region for each in harness.app.screen.query(f".{kind}")]
            assert len(items) > 3
            text = harness.app.screen.query_one("#deciding").region
            assert {item.x for item in items} == {text.x}
            assert {after.y - before.bottom for before, after in pairwise(items)} == {1}

    drive(scenario)


def test_every_key_the_page_names_answers_on_the_page(seeded_cache: Path) -> None:
    """Catches "press n": it is a key of the Dashboard, so here it did nothing and looked like a
    bug. What belongs to another tab is told by the tab's name."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.INFO)
            assert re.findall(r"[Pp]ress (\w)\b", words(harness.app)) == ["g", "g"]

    drive(scenario)


def test_the_guide_opens_with_a_click_too(seeded_cache: Path) -> None:
    """Catches a button that is only drawn, one that takes the focus from the page, after
    which the arrows would not scroll, and one that looks like the text around it."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=(80, 40)) as pilot:
            await go(pilot, Tab.INFO)
            screen = harness.app.screen
            page = screen.query_one("#page")
            page.scroll_to_widget(screen.query_one("#guide"), animate=False)
            await pilot.pause()
            await pilot.click("#guide")
            await pilot.hover("#page")
            await pilot.pause()
            assert screen.focused is page
            spot = screen.query_one("#guide").region
            drawn = screen.get_style_at(spot.x + 5, spot.y)
            assert drawn.bgcolor is not None and drawn.bgcolor.name == PALETTE["accent"]
            assert drawn.color is not None and drawn.color.name == PALETTE["background"]

    drive(scenario)
    assert harness.opener.calls == [("url", GUIDE_URL)]


def test_the_must_have_line_carries_the_link(seeded_cache: Path) -> None:
    """Catches the guide offered only far down the page: the reader learns of the key here, on
    the first screen, and must be able to go from here."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=(80, 40)) as pilot:
            await go(pilot, Tab.INFO)
            step = harness.app.screen.query(".step .said").first().region
            text = str(harness.app.screen.query(".step .said").first(Static).render())
            link = text.splitlines()[-1]
            assert "click here" in link and len(link) <= step.width  # it must not wrap
            await pilot.click(offset=(step.x + 10, step.bottom - 1))
            await pilot.pause()

    drive(scenario)
    assert harness.opener.calls == [("url", GUIDE_URL)]


def test_the_list_of_changes_stands_apart(seeded_cache: Path) -> None:
    """Catches the list touching the sentences around it, which the owner found hard to read."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.INFO)
            screen = harness.app.screen
            items = [each.region for each in screen.query(".change")]
            assert items[0].y - screen.query_one("#changing").region.bottom == 1
            assert screen.query_one("#changed").region.y - items[-1].bottom == 1
            left = {screen.query_one(name).region.x for name in ("#changing", "#changed")}
            assert left == {screen.query_one("#deciding").region.x}

    drive(scenario)
