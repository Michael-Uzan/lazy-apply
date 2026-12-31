"""The app side of a reload, under a pilot: who receives the new session, what a running job
keeps, and what the owner is told when a file cannot be loaded."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from dashboard_fixtures import STRONG, Harness, Held
from evidence_fixtures import add_templated
from lazyapply_core.domain import JobState
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.store import StoreError
from lazyapply_core.tui import queue as queue_module
from lazyapply_core.tui import reload as reload_module
from lazyapply_core.tui.dashboard import DashboardScreen
from lazyapply_core.tui.profile.tab_screen import ProfileSaved
from lazyapply_core.tui.reload import Reloaded, ReloadFailed
from lazyapply_core.tui.review.screen import ReviewScreen
from lazyapply_core.tui.tabs.names import Tab
from profile_fixtures import back_from_editor, edit_file, field, shown
from reload_fixtures import copy_of_example, wait_for
from review_fixtures import Harness as ReviewHarness
from tabs_fixtures import go
from tui_fixtures import drive

NEW_ID = "ev_northwind__design-system-rebuild"


def test_a_facts_save_reaches_the_queue_the_reviser_and_the_dashboard(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a hand-over that updates the app and leaves the queue or a screen
    on the old profile: the next posting would still be judged for it."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            await go(pilot, Tab.FACTS)
            screen = harness.app.screen
            field(screen, "f-headline").value = "Staff Engineer"
            await pilot.press("ctrl+s")
            await harness.settle(pilot)
            await wait_for(
                pilot, lambda: harness.app.session.profile.headline == "Staff Engineer", "reload"
            )
            session = harness.app.session
            assert session.profile.headline == "Staff Engineer"
            assert harness.app.queue._session is session
            assert harness.app.reviser._session is session
            dashboard = harness.app.tabs[Tab.DASHBOARD]
            assert isinstance(dashboard, DashboardScreen) and dashboard._session is session
            assert screen._session is session  # type: ignore[attr-defined]  # the screen under save

    drive(scenario)


def test_a_story_changed_in_an_editor_is_reloaded_on_return(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a screen that follows an outside edit with its own form but never
    tells the app: the story would show on the screen and not be searched."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            await go(pilot, Tab.EVIDENCE)
            add_templated(harness.session.settings.profile_path)
            await back_from_editor(pilot)
            await wait_for(pilot, lambda: NEW_ID in harness.app.session.evidence, "reload")

    drive(scenario)


def test_a_running_job_keeps_the_evidence_it_started_with(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a hand-over that mutates the evidence dict in place: a posting
    halfway through would cite a story its retrieval never saw."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    harness.add(STRONG)
    seen: list[dict[str, Any]] = []

    class Watching(Held):
        def __call__(self, job: Any, posting: str, **kwargs: Any) -> Any:
            seen.append(kwargs["evidence"])
            return super().__call__(job, posting, **kwargs)

    held = Watching()
    monkeypatch.setattr(queue_module, "run_job", held)

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            await held.wait_started(pilot)
            add_templated(harness.session.settings.profile_path)
            harness.app.post_message(ProfileSaved())
            await wait_for(pilot, lambda: NEW_ID in harness.app.session.evidence, "reload")
            held.release.set()
            await harness.settle(pilot)

    drive(scenario)
    assert NEW_ID not in seen[0]
    assert NEW_ID in harness.app.session.evidence


def test_a_setting_changed_during_a_reload_is_kept(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a hand-over that installs the reloaded session whole: it was built
    from the settings before the change, and the change would be undone."""
    from lazyapply_core.preferences import change
    from lazyapply_core.tui.settings_screen import SettingsChanged

    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    old = harness.session

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            settings = change("thresholds.min_score", 99, current=old.settings)
            harness.app.post_message(SettingsChanged(settings))
            await pilot.pause()
            harness.app.post_message(Reloaded(replace(old, evidence={})))
            await pilot.pause()
            assert harness.app.session.deps.thresholds.min_score == 99
            assert harness.app.session.evidence == {}

    drive(scenario)


def test_a_broken_file_keeps_the_old_session_and_says_so(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a failed reload that is swallowed (the owner thinks the story is
    in use) or one that replaces the session with a half-loaded one."""
    data = copy_of_example(tmp_path)
    harness = Harness(seeded_cache, data)
    old = harness.session

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            (data / "evidence" / "orchid.md").write_text("## no front matter\n")
            harness.app.post_message(ProfileSaved())
            await wait_for(pilot, lambda: bool(harness.app._notifications), "a notification")
            texts = [note.message for note in harness.app._notifications]
            assert any(text.startswith("saved; not in use yet: ") for text in texts)
            assert harness.app.session is old

    drive(scenario)


def test_a_failure_message_is_not_read_as_markup(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches an error carrying file text into a notification as markup: a
    bracket in a story's text would crash the app that was only told about it."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            harness.app.post_message(ReloadFailed("saved; not in use yet: [/oops] [bold"))
            await pilot.pause()
            assert "[/oops] [bold" in shown(harness.app.screen)

    drive(scenario)


def test_the_first_story_ever_starts_a_waiting_posting(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a hand-over that swaps the session and never wakes the queue: the
    posting pasted before there was any evidence would wait for a restart. Also
    that the app started with no store built still gets a searchable one."""
    data = copy_of_example(tmp_path)
    saved = tmp_path / "saved"
    shutil.copytree(data / "evidence", saved)
    for each in (data / "evidence").glob("*.md"):
        each.unlink()
    harness = Harness(seeded_cache, data)
    job = harness.add(STRONG)
    assert harness.session.evidence == {}

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            await pilot.pause()
            for each in saved.glob("*.md"):
                shutil.copy(each, data / "evidence" / each.name)
            harness.app.post_message(ProfileSaved())
            await wait_for(
                pilot,
                lambda: (
                    harness.job(job.job_id).state is not JobState.QUEUED
                    and not harness.app.queue.busy
                ),
                "the waiting posting to run",
            )

    drive(scenario)
    assert harness.job(job.job_id).state in (JobState.READY, JobState.DOESNT_FIT)


def test_a_cv_stored_before_a_story_was_deleted_still_opens(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a review screen that looks a cited story up in the session's
    evidence and raises once a reload has removed it, closing the app."""
    harness = ReviewHarness(seeded_cache, data=copy_of_example(tmp_path))
    gone = {k: v for k, v in harness.session.evidence.items() if not k.startswith("ev_northwind")}

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            harness.app.post_message(Reloaded(replace(harness.session, evidence=gone)))
            await pilot.pause()
            await harness.open(pilot)
            screen = harness.screen
            assert isinstance(harness.app.screen, ReviewScreen)
            assert "has changed" in (screen.refusal or "")

    drive(scenario)


@pytest.mark.parametrize("error", [EmbeddingError("no key"), StoreError("down")])
def test_a_provider_or_store_failure_keeps_the_old_session_and_says_so(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """Catches a reload that handles only bad files: an embedding provider that is
    offline or a store that is down would end the thread silently, and the owner would
    believe the story was in use."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    old = harness.session

    def boom(session: object) -> object:
        raise error

    monkeypatch.setattr(reload_module, "reloaded", boom)

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            add_templated(old.settings.profile_path)
            harness.app.post_message(ProfileSaved())
            await wait_for(pilot, lambda: bool(harness.app._notifications), "a notification")
            texts = [note.message for note in harness.app._notifications]
            assert any(str(error) in text for text in texts)
            assert harness.app.session is old

    drive(scenario)


def test_new_facts_beside_a_broken_story_are_used_and_said_so(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches "saved; not in use yet" said of facts that are in use, and a broken story that
    is not mentioned at all because the facts went through."""
    data = copy_of_example(tmp_path)
    harness = Harness(seeded_cache, data)

    async def scenario() -> None:
        async with harness.app.run_test(size=(160, 50)) as pilot:
            (data / "evidence" / "orchid.md").write_text("## no front matter\n")
            edit_file(data / "profile.json", headline="Staff Engineer")
            harness.app.post_message(ProfileSaved())
            await wait_for(pilot, lambda: bool(harness.app._notifications), "a notification")
            (text,) = [note.message for note in harness.app._notifications]
            assert text.startswith("facts in use; stories not updated yet: ")
            assert "orchid.md" in text
            assert harness.app.session.profile.headline == "Staff Engineer"
            assert harness.app.session.evidence == harness.session.evidence

    drive(scenario)
