"""The tab bar and its keys: what switches, what does not, and what a switch must not lose."""

from __future__ import annotations

from itertools import combinations
from pathlib import Path
from typing import Any

import pytest
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, TextArea

from dashboard_fixtures import STRONG
from evidence_fixtures import pick
from lazyapply_core.domain import JobState
from lazyapply_core.jobs.states import advance
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.dashboard import DashboardScreen
from lazyapply_core.tui.failed import FailedScreen
from lazyapply_core.tui.fit_result import FitResultScreen
from lazyapply_core.tui.paste import PasteScreen
from lazyapply_core.tui.posting_view import PostingView
from lazyapply_core.tui.profile.evidence_list import EvidenceList
from lazyapply_core.tui.profile.evidence_tab import EvidenceTab
from lazyapply_core.tui.profile.facts_save import DropStories
from lazyapply_core.tui.profile.polish_questions import QuestionBoxes
from lazyapply_core.tui.profile.template_picker import TemplatePicker
from lazyapply_core.tui.review.terms import TermPicker
from lazyapply_core.tui.tabs.bar import TabBar
from lazyapply_core.tui.tabs.bar_look import ARROW, TALL_ARROW
from lazyapply_core.tui.tabs.names import Tab
from polish_fixtures import DASHBOARD, open_polish
from profile_fixtures import field
from tabs_fixtures import Tabs, go
from tui_fixtures import drive

SIZE = (160, 50)


def stored(tabs: Tabs, state: JobState) -> str:
    """A posting that failed or did not fit, on disk before the app runs."""
    running = advance(tabs.add(STRONG), JobState.RUNNING)
    ended = (
        advance(running, state, error="boom")
        if state is JobState.FAILED
        else advance(running, state, verdict="weak")
    )
    tabs.session.jobs.save(ended)

    return ended.job_id


def test_a_digit_opens_its_tab_from_every_tab(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a key bound on some screens only, or one that opens a second copy of a tab:
    the screen that shows must be the app's own."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            # There and back for every pair, so each switch is made once.
            for start, target in combinations(Tab, 2):
                await go(pilot, start)
                for tab in (target, start):
                    await go(pilot, tab)
                    assert tabs.app.current_mode == tab, (start, target)
                    assert tabs.app.screen is tabs.app.tabs[tab]

    drive(scenario)


def test_a_click_opens_a_tab(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a bar that only shows: every other thing on screen answers the mouse."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            for target in Tab:
                await pilot.click(f"#tab-{target}")
                await pilot.pause()
                assert tabs.app.current_mode == target

    drive(scenario)


@pytest.mark.parametrize("state", [JobState.FAILED, JobState.DOESNT_FIT])
def test_what_is_open_inside_the_dashboard_stays(
    tmp_path: Path, seeded_cache: Path, state: JobState
) -> None:
    """Catches digits that die on a screen opened inside a tab, a switch that closes it, and
    the tab's own number throwing the reader out of it."""
    tabs = Tabs(tmp_path, seeded_cache)
    job_id = stored(tabs, state)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            tabs.dashboard().select(job_id)
            await pilot.press("enter")
            await pilot.pause()
            inside = tabs.app.screen
            assert isinstance(inside, FailedScreen | FitResultScreen)
            for target in Tab:
                await go(pilot, target)
                assert tabs.app.current_mode == target
                await go(pilot, Tab.DASHBOARD)
                assert tabs.app.screen is inside
            await pilot.press("escape")
            await pilot.pause()
            assert isinstance(tabs.app.screen, DashboardScreen)

    drive(scenario)


def test_an_open_polish_stays_with_its_answers(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a switch that closes the polish: the call was paid for, and the answers typed
    since are nowhere else."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await pick(pilot, tabs.evidence, DASHBOARD)
            screen = await open_polish(pilot)
            box = screen.query_one(QuestionBoxes).query(TextArea).first()
            box.focus()
            await pilot.press("4", "2")
            assert tabs.app.screen is screen  # digits in a box are text
            typed = screen.query_one(QuestionBoxes).typed()
            assert any("42" in answer for _, answer in typed)
            await pilot.press("escape")
            await go(pilot, Tab.FACTS)
            assert tabs.app.screen is tabs.facts
            await go(pilot, Tab.EVIDENCE)
            assert tabs.app.screen is screen
            assert screen.query_one(QuestionBoxes).typed() == typed

    drive(scenario)


def test_a_digit_in_a_field_is_text(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches the anti-goal of the whole change: a phone number typed into Facts that jumps
    from tab to tab."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.FACTS)
            phone = field(tabs.facts, "f-phone")
            phone.value = ""
            phone.focus()
            await pilot.press("2", "3", "q")
            assert phone.value == "23q"
            assert tabs.app.current_mode == Tab.FACTS
            await pilot.press("escape")
            await go(pilot, Tab.EVIDENCE)
            assert tabs.app.current_mode == Tab.EVIDENCE

    drive(scenario)


def boxes(tabs: Tabs) -> list[ModalScreen[Any]]:
    job = tabs.add(STRONG)

    return [
        PasteScreen(),
        PostingView(job, STRONG, tabs.opener),
        Confirm("Sure?"),
        TermPicker(("react", "python"), "emphasize with"),
        TemplatePicker(tabs.session.settings.evidence_dir, tabs.session.profile),
        DropStories([Path("northwind.md")]),
    ]


@pytest.mark.parametrize("index", range(6))
def test_under_a_box_the_tabs_do_nothing(tmp_path: Path, seeded_cache: Path, index: int) -> None:
    """Catches a question left open on a tab nobody sees: its answer would be given later, to
    something forgotten."""
    tabs = Tabs(tmp_path, seeded_cache)
    tabs.app.queue.paused_reason = "test"
    box = boxes(tabs)[index]

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            cell = tabs.app.screen.query_one("#tab-info").region
            tabs.app.push_screen(box)
            await pilot.pause()
            await pilot.press("0", "2")
            await pilot.click(offset=(cell.x + 1, cell.y + 1))
            await pilot.pause()
            assert tabs.app.current_mode == Tab.DASHBOARD
            assert tabs.app.screen is box

    drive(scenario)


def test_the_old_letters_open_nothing(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches two ways to one place, one of them in no key line."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await pilot.press("f", "v", "s")
            await pilot.pause()
            assert tabs.app.screen is tabs.app.tabs[Tab.DASHBOARD]

    drive(scenario)


def test_esc_leaves_review_and_no_other_tab(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches ``esc`` popping a tab off its own stack, which leaves a blank screen."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            for tab in Tab:
                await go(pilot, tab)
                await pilot.press("escape", "escape")
                await pilot.pause()
                expected = Tab.DASHBOARD if tab is Tab.REVIEW else tab
                assert tabs.app.current_mode == expected
                assert tabs.app.screen is tabs.app.tabs[expected]

    drive(scenario)


def test_facts_keeps_its_typing_and_its_cursor(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a form redrawn on the way back: typing lost by a switch is the other
    anti-goal. A click is how one leaves with a field focused."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.FACTS)
            box = field(tabs.facts, "f-headline")
            box.value = "Half a head"
            box.focus()
            await pilot.click("#tab-info")
            await pilot.pause()
            assert tabs.app.current_mode == Tab.INFO
            await go(pilot, Tab.FACTS)
            assert box.value == "Half a head"
            assert tabs.facts.focused is box

    drive(scenario)


def test_evidence_keeps_its_story_its_row_and_its_scroll(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a list or a form filled again on every visit: the reader would look for their
    place each time."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=(160, 24)) as pilot:
            await go(pilot, Tab.EVIDENCE)
            form = await pick(pilot, tabs.evidence, DASHBOARD)
            tabs.evidence.query_one("#e-title", Input).value = "Half a title"
            form.scroll_to(y=3, animate=False)
            await pilot.pause()
            row = tabs.evidence.query_one(EvidenceList).highlighted
            scroll = form.scroll_y
            assert scroll > 0
            await go(pilot, Tab.DASHBOARD)
            await go(pilot, Tab.EVIDENCE)
            assert tabs.evidence.query_one("#e-title", Input).value == "Half a title"
            assert tabs.evidence.query_one(EvidenceList).highlighted == row
            assert tabs.evidence.query_one(EvidenceTab).scroll_y == scroll

    drive(scenario)


def test_the_dashboard_and_the_open_cv_keep_their_cursors(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches ``enter`` building a new Review each time, and a list drawn from the top."""
    tabs = Tabs(tmp_path, seeded_cache)
    first, _ = tabs.ready(), tabs.ready(positions=1)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            tabs.dashboard().select(first.job_id)
            await pilot.press("enter")
            await pilot.pause()
            assert tabs.app.current_mode == Tab.REVIEW
            assert tabs.review.job is not None and tabs.review.job.job_id == first.job_id
            assert "Review" in tabs.bar() and (first.company or first.title or "") in tabs.bar()
            await pilot.press("down", "down")
            row = tabs.review.query_one("#cv", OptionList).highlighted
            await pilot.press("escape")
            await pilot.pause()
            picked = tabs.dashboard().query_one("#jobs", OptionList).highlighted_option
            assert picked is not None and picked.id == first.job_id
            await go(pilot, Tab.REVIEW)
            assert tabs.review.query_one("#cv", OptionList).highlighted == row

    drive(scenario)


def test_an_open_settings_field_stays_open(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches the reread on opening closing the field, or writing the old value over it."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.SETTINGS)
            tabs.settings.select("max_years_back")
            await pilot.press("enter", "ctrl+a", "ctrl+k", "9")
            row = tabs.settings.query_one(".editing")
            await pilot.click("#tab-facts")
            await pilot.pause()
            await go(pilot, Tab.SETTINGS)
            assert tabs.settings.query_one(".editing") is row
            assert row.query_one(Input).value == "9"
            assert tabs.settings.focused is row.query_one(Input)

    drive(scenario)


def test_the_dot_follows_what_is_unsaved(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a dot that needs a switch to appear, one that stays after the save, and a new
    empty card taken for no change."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await pick(pilot, tabs.evidence, DASHBOARD)
            assert "•" not in tabs.bar()
            title = tabs.evidence.query_one("#e-title", Input)
            title.focus()
            await pilot.press("end", "x")
            await pilot.pause()
            assert "3 Evidence •" in tabs.bar()
            await pilot.press("backspace")
            await pilot.pause()
            assert "•" not in tabs.bar()
            await pilot.press("x", "ctrl+s")
            await tabs.settle(pilot)
            assert "•" not in tabs.bar()
            await pilot.press("escape")
            await go(pilot, Tab.FACTS)
            tabs.facts.query_one("#add-positions", Button).press()
            await pilot.pause()
            await pilot.pause()
            assert "2 Facts •" in tabs.bar()
            tabs.facts.set_focus(None)
            await go(pilot, Tab.DASHBOARD)
            assert "2 Facts •" in tabs.bar()  # and on the other tabs' bars

    drive(scenario)


@pytest.mark.parametrize(("width", "height"), [(160, 3), (133, 1), (120, 1), (80, 1)])
def test_the_bar_fits_its_width(
    tmp_path: Path, seeded_cache: Path, width: int, height: int
) -> None:
    """Catches a last cell pushed off the edge: Info is where a new user should look first."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=(width, 30)) as pilot:
            await go(pilot, Tab.FACTS)
            field(tabs.facts, "f-headline").value = "Typed"
            await pilot.pause()
            bar = tabs.app.screen.query_one(TabBar)
            assert bar.region.height == height
            last = bar.query_one("#tab-info").region
            assert last.width > 0 and last.right <= bar.region.right
            assert "0 Info" in tabs.bar() and "2 Facts •" in tabs.bar()

    drive(scenario)


@pytest.mark.parametrize(("width", "arrow"), [(160, TALL_ARROW), (80, ARROW)])
def test_an_arrow_is_as_tall_as_the_bars_text(
    tmp_path: Path, seeded_cache: Path, width: int, arrow: str
) -> None:
    """Catches a one-line arrow beside two lines of text: it stands by the names alone and
    reads as off centre."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=(width, 30)) as pilot:
            await pilot.pause()
            arrows = tabs.app.screen.query(".arrow")
            assert [str(each.render()) for each in arrows] == [arrow] * 4

    drive(scenario)


def test_every_key_line_begins_with_the_tabs(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a tab whose key line forgets the one thing that works everywhere."""
    tabs = Tabs(tmp_path, seeded_cache)

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            for tab in Tab:
                await go(pilot, tab)
                line = str(tabs.app.screen.query_one("#keys").render())
                assert line.startswith("0-5 tabs"), tab
                assert "esc close" not in line

    drive(scenario)


def test_a_paste_updates_the_bar(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a bar told only of what the worker does: with the queue paused, a new posting
    would leave "no postings yet" standing."""
    tabs = Tabs(tmp_path, seeded_cache)
    tabs.app.queue.paused_reason = None

    async def scenario() -> None:
        async with tabs.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            assert "no postings yet" in tabs.bar()
            await pilot.press("n")
            await pilot.pause()
            tabs.app.screen.query_one(TextArea).text = STRONG
            await pilot.press("ctrl+s")
            await tabs.settle(pilot)
            await pilot.pause()
            assert "1 ready" in tabs.bar()
            await pilot.press("p")
            await pilot.pause()
            assert "paused" in tabs.bar()

    drive(scenario)
