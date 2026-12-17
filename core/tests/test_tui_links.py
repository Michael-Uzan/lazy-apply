"""A posting's link: kept from the paste box, opened by ``l`` on every screen."""

from __future__ import annotations

from pathlib import Path

from textual.widgets import Input, TextArea

from dashboard_fixtures import BAD, LINK, STRONG, Harness, paste
from lazyapply_core.tui.fit_result import FitResultScreen
from lazyapply_core.tui.paste import PasteScreen
from tui_fixtures import drive


def test_a_link_in_the_paste_is_kept_and_l_opens_it(seeded_cache: Path) -> None:
    """Catches the link field left empty when the pasted text holds one, or
    ``l`` reaching nothing: the link is the owner's only way back to the post."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await paste(pilot, f"{BAD}\nApply: {LINK}")
            await harness.settle(pilot)
            await pilot.press("l")
            await pilot.pause()

    drive(scenario)
    (job,) = harness.session.jobs.jobs(harness.session.profile.profile_id)
    assert job.url == LINK
    assert harness.opener.calls == [("url", LINK)]


def test_a_link_that_is_not_a_web_address_is_refused(seeded_cache: Path) -> None:
    """Catches a typo saved as the link: ``l`` would hand the browser
    something it cannot open, long after the paste box is gone."""
    harness = Harness(seeded_cache)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await paste(pilot, STRONG, link="linkedin.com/jobs/view/1")
            assert isinstance(harness.app.screen, PasteScreen)

    drive(scenario)
    assert harness.session.jobs.jobs(harness.session.profile.profile_id) == ()


def test_l_on_the_fit_result_opens_the_link(seeded_cache: Path) -> None:
    """Catches ``l`` bound on the dashboard only: a posting that does not
    fit is the one most worth rereading on the site."""
    harness = Harness(seeded_cache)
    job = harness.add(BAD, url=LINK)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            harness.dashboard().select(job.job_id)
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(harness.app.screen, FitResultScreen)
            await pilot.press("l")
            await pilot.pause()

    drive(scenario)
    assert harness.opener.calls == [("url", LINK)]


def test_a_cleared_link_stays_cleared(seeded_cache: Path) -> None:
    """Catches an empty field read as "not filled yet": the link came back on
    the next keystroke, and again on save, so a wrong one could not be removed."""
    harness = Harness(seeded_cache)
    harness.app.queue.paused_reason = "test"

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await pilot.press("n")
            await pilot.pause()
            area, field = (pilot.app.screen.query_one(kind) for kind in (TextArea, Input))
            area.text = f"{BAD}\n{LINK}"
            await pilot.pause()
            assert field.value == LINK
            field.value = ""
            area.text = f"{BAD}\n{LINK} and more"
            await pilot.pause()
            assert field.value == ""
            await pilot.press("ctrl+s")
            await pilot.pause()
            # and the box opened again does not bring it back
            await pilot.press("e")
            await pilot.pause()
            assert pilot.app.screen.query_one(Input).value == ""
            await pilot.press("ctrl+s")
            await pilot.pause()

    drive(scenario)
    (job,) = harness.session.jobs.jobs(harness.session.profile.profile_id)
    assert job.url is None


def test_editing_the_text_updates_a_link_the_box_filled(seeded_cache: Path) -> None:
    """Catches the cleared-link fix freezing the field on every edit: a link
    the owner never touched still follows the text."""
    harness = Harness(seeded_cache)
    harness.add(f"{BAD}\n{LINK}", url=LINK)
    harness.app.queue.paused_reason = "test"
    other = "https://jobs.example/2"

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await pilot.press("e")
            await pilot.pause()
            pilot.app.screen.query_one(TextArea).text = f"{BAD}\n{other}"
            await pilot.pause()
            assert pilot.app.screen.query_one(Input).value == other

    drive(scenario)
