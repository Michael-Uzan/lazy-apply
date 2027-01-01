"""Settings changed while the app runs: the next posting uses them, the
running one does not, and nothing already loaded is loaded again.

A change goes in as the settings screen sends it: saved through
``preferences``, then ``SettingsChanged`` to the app. The screen itself is
tested in ``test_tui_settings.py``.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import pytest
from textual.widgets import TextArea

from dashboard_fixtures import BAD, STRONG, Harness, Held, paste
from lazyapply_core.domain import JobState, Mode, Move
from lazyapply_core.models import VERSIONS
from lazyapply_core.preferences import change
from lazyapply_core.service import with_models
from lazyapply_core.settings_file import OFFERED
from lazyapply_core.tui import queue as queue_module
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.paste import PasteScreen
from lazyapply_core.tui.profile.polish_screen import PolishScreen
from lazyapply_core.tui.review.rows import RowKind
from lazyapply_core.tui.review.screen import ReviewScreen
from lazyapply_core.tui.session import Session, retuned
from lazyapply_core.tui.settings_screen import SettingsChanged
from polish_fixtures import until
from test_claude_polisher import StubClient, _request
from tui_fixtures import drive


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in OFFERED:
        monkeypatch.delenv(name.partition(".")[0].upper(), raising=False)


async def retune(harness: Harness, pilot: Any, name: str, value: object) -> None:
    """Save one setting and tell the app, as the settings screen does."""
    settings = change(name, value, current=harness.app.session.settings)
    harness.app.post_message(SettingsChanged(settings))
    await pilot.pause()


def bullet_offering(screen: ReviewScreen, move: Move) -> str:
    for row in screen.rows:
        item = screen.target_for(row)
        if row.kind is RowKind.BULLET and item is not None and move in item.moves:
            return row.spec
    raise AssertionError(f"no bullet offers {move}")


async def idle(harness: Harness, pilot: Any) -> None:
    for _ in range(1000):
        await pilot.pause(0.02)
        if not harness.app.queue.busy and not harness.app.reviser.running:
            await pilot.pause()
            return
    raise AssertionError("the app never went idle")


def notices(harness: Harness) -> str:
    return "\n".join(notice.message for notice in harness.app._notifications)


def test_the_next_posting_uses_the_new_threshold(
    seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a queue that keeps the session it was built with: the change
    would wait for a restart. Also a change that reaches the running posting,
    whose fit was judged against the old values."""
    harness = Harness(seeded_cache)
    first, second = harness.add(STRONG), harness.add(STRONG)
    held = Held()
    monkeypatch.setattr(queue_module, "run_job", held)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await held.wait_started(pilot)
            await retune(harness, pilot, "thresholds.min_score", 100)
            held.release.set()
            await harness.settle(pilot)

    drive(scenario)
    assert harness.job(first.job_id).state is JobState.READY
    assert harness.job(second.job_id).state is JobState.DOESNT_FIT


def test_a_running_posting_keeps_its_output_folder(
    seeded_cache: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the folder read when the PDF is written rather than when the
    posting started, and a new folder that never reaches the queue."""
    harness = Harness(seeded_cache)
    old = harness.session.out_dir
    first, second = harness.add(STRONG, Mode.QUICK), harness.add(STRONG, Mode.QUICK)
    held = Held()
    monkeypatch.setattr(queue_module, "run_job", held)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await held.wait_started(pilot)
            await retune(harness, pilot, "out_dir", str(tmp_path / "new"))
            held.release.set()
            await harness.settle(pilot)

    drive(scenario)
    paths = [harness.job(job.job_id).exported_path for job in (first, second)]
    assert all(path is not None for path in paths)
    assert Path(str(paths[0])).is_relative_to(old)
    assert Path(str(paths[1])).is_relative_to(tmp_path / "new" / "dana-levi")


def test_the_revision_limit_changes_at_once(seeded_cache: Path) -> None:
    """Catches the reviser keeping the limits it started with."""
    harness = Harness(seeded_cache)
    job = harness.add(STRONG)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            await retune(harness, pilot, "max_revisions", 1)
            harness.dashboard().select(job.job_id)
            await pilot.press("enter")
            await pilot.pause()
            screen = harness.app.screen
            assert isinstance(screen, ReviewScreen)
            for _ in range(2):
                screen.select(bullet_offering(screen, Move.SHORTER))
                await pilot.press("s")
                await idle(harness, pilot)
            assert "at most 1 times" in notices(harness)

    drive(scenario)


def test_an_export_from_review_uses_the_new_folder(seeded_cache: Path, tmp_path: Path) -> None:
    """Catches a review screen opened with the session the app started with,
    and an earlier export whose ``o`` follows the new folder to nothing."""
    harness = Harness(seeded_cache)
    earlier, later = harness.add(STRONG), harness.add(STRONG)

    async def export(pilot: Any, job_id: str) -> None:
        harness.dashboard().select(job_id)
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("p")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.settle(pilot)
            await export(pilot, earlier.job_id)
            await retune(harness, pilot, "out_dir", str(tmp_path / "new"))
            await export(pilot, later.job_id)
            harness.dashboard().select(earlier.job_id)
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("o")
            await pilot.pause()

    drive(scenario)
    before = Path(str(harness.job(earlier.job_id).exported_path))
    after = Path(str(harness.job(later.job_id).exported_path))
    assert before.is_relative_to(seeded_cache / "out")
    assert after.is_relative_to(tmp_path / "new" / "dana-levi")
    assert harness.opener.calls[-1] == ("open", str(before))


def test_the_paste_box_opens_in_the_default_mode(seeded_cache: Path) -> None:
    """Catches deep written into the box for good, and a new default that
    rewrites the mode of postings already waiting or being edited."""
    harness = Harness(seeded_cache)
    harness.app.queue.paused_reason = "test"
    waiting = harness.add(STRONG, Mode.DEEP)

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await retune(harness, pilot, "default_mode", Mode.QUICK)
            await pilot.press("n")
            await pilot.pause()
            box = harness.app.screen
            assert isinstance(box, PasteScreen)
            assert box.mode is Mode.QUICK
            await pilot.press("escape")
            await pilot.pause()
            await paste(pilot, BAD)
            harness.dashboard().select(waiting.job_id)
            await pilot.press("e")
            await pilot.pause()
            edit = harness.app.screen
            assert isinstance(edit, PasteScreen)
            assert edit.mode is Mode.DEEP
            assert edit.query_one(TextArea).text == STRONG

    drive(scenario)
    modes = {job.job_id: job.mode for job in harness.session.jobs.jobs("dana-levi")}
    assert modes.pop(waiting.job_id) is Mode.DEEP
    assert list(modes.values()) == [Mode.QUICK]


def test_nothing_is_reloaded(seeded_cache: Path, _own_home: Path) -> None:
    """Catches a new session built from scratch: the evidence would be read
    and embedded again, and ``--top-k`` given at start would be lost."""
    session = Harness(seeded_cache).session
    settings = change("max_years_back", 10, current=session.settings)

    fresh = retuned(session, settings)

    assert fresh.settings.max_years_back == 10
    assert fresh.deps.limits.max_years_back == 10
    same = ("store", "embedder", "cvs", "extractor", "evaluator", "composer", "bullets")
    for name in same:
        assert getattr(fresh.deps, name) is getattr(session.deps, name), name
    assert fresh.evidence is session.evidence
    assert fresh.profile is session.profile
    assert fresh.top_k == session.top_k
    assert fresh.jobs is session.jobs
    assert (fresh.settings.data_dir, fresh.settings.cache_dir) == (
        session.settings.data_dir,
        session.settings.cache_dir,
    )


def test_an_unusable_output_folder_does_not_hold_back_the_other_settings(
    seeded_cache: Path, tmp_path: Path
) -> None:
    """Catches a drive unplugged mid-session: a threshold lowered then is
    saved, shown as changed, and silently not used."""
    harness = Harness(seeded_cache)
    folder = tmp_path / "drive"

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await retune(harness, pilot, "out_dir", str(folder))
            folder.touch()  # a file where the folder was: nothing can be written under it
            await retune(harness, pilot, "thresholds.min_score", 100)
            assert harness.app.session.deps.thresholds.min_score == 100
            assert harness.app.session.out_dir == folder / "dana-levi"

    drive(scenario)


# --- The models ----------------------------------------------------------------


def over(client: object, session: Session) -> Session:
    """``session`` with the real stages in place of the fakes, and ``client`` answering them."""
    deps = dataclasses.replace(session.deps, fake=False, client=client)

    return dataclasses.replace(session, deps=with_models(deps, session.settings))


STAGES = ("extractor", "evaluator", "composer", "polisher")


def test_a_changed_model_reaches_the_next_session(seeded_cache: Path) -> None:
    """Catches ``retuned`` swapping the thresholds alone, as it did: the screen would show the
    new model and every call would go to the old one until a restart."""
    session = over(object(), Harness(seeded_cache).session)
    settings = session.settings.model_copy(update={"composition_model": "opus"})

    fresh = retuned(session, settings)

    assert session.deps.composer.model_id == VERSIONS["sonnet"]
    assert fresh.deps.composer.model_id == VERSIONS["opus"]


def test_changing_a_model_reloads_nothing(seeded_cache: Path) -> None:
    """Catches the whole of ``build_deps`` run again: the evidence would be embedded once more
    for a change that has nothing to do with it."""
    session = over(object(), Harness(seeded_cache).session)
    settings = session.settings.model_copy(update={"polish_model": "haiku"})

    fresh = retuned(session, settings)

    for name in ("store", "embedder", "client", "cvs", "bullets", "run"):
        assert getattr(fresh.deps, name) is getattr(session.deps, name), name
    assert fresh.evidence is session.evidence


def test_another_setting_keeps_the_stages(seeded_cache: Path) -> None:
    """Catches the stages built again on every keypress on Settings."""
    session = over(object(), Harness(seeded_cache).session)
    settings = change("thresholds.min_score", 50, current=session.settings)

    fresh = retuned(session, settings)

    for name in STAGES:
        assert getattr(fresh.deps, name) is getattr(session.deps, name), name


def test_a_backend_edited_meanwhile_is_not_picked_up(seeded_cache: Path) -> None:
    """Catches a client built from the settings as they are now. A key or ``MODEL_BACKEND``
    edited in ``.env`` takes a restart, as the key panel says, and a change of model must not
    start billing a key halfway through."""
    client = object()
    session = over(client, Harness(seeded_cache).session)
    settings = session.settings.model_copy(
        update={"composition_model": "opus", "model_backend": "api", "anthropic_api_key": "made"}
    )

    fresh = retuned(session, settings)

    assert fresh.deps.client is client
    assert fresh.deps.composer._client is client  # type: ignore[attr-defined]  # the real one


def test_the_fakes_stay_the_fakes(seeded_cache: Path) -> None:
    """Catches a ``--fake`` run that calls Claude after a model is changed in it."""
    session = Harness(seeded_cache).session
    settings = session.settings.model_copy(update={"composition_model": "opus"})

    fresh = retuned(session, settings)

    for name in STAGES:
        assert getattr(fresh.deps, name) is getattr(session.deps, name), name


def test_an_open_polish_screen_asks_the_new_model(seeded_cache: Path) -> None:
    """Catches a polish screen left with what it was opened with: its model is gone, the owner
    picks another on Settings, comes back, and ``r`` asks the one that is gone again."""
    harness = Harness(seeded_cache)
    client = StubClient()
    harness.session = over(client, harness.session)
    harness.app = LazyApplyApp(harness.session)
    app = harness.app

    async def scenario() -> None:
        async with app.run_test() as pilot:
            screen = PolishScreen(
                _request(),
                background=app.background,
                deps=harness.session.deps,
                accept=lambda accepted: None,
            )
            await app.push_screen(screen)
            await until(pilot, lambda: not screen.busy)
            settings = app.session.settings.model_copy(update={"polish_model": "sonnet"})
            app.post_message(SettingsChanged(settings))
            await pilot.pause()
            await pilot.press("r")
            await until(pilot, lambda: len(client.messages.calls) == 2 and not screen.busy)

    drive(scenario)
    asked = [call["model"] for call in client.messages.calls]
    assert asked == [VERSIONS["opus"], VERSIONS["sonnet"]]
