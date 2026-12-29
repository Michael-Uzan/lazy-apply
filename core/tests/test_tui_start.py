"""Starting the real clients with something missing: the app opens, says what is missing, and
nothing queued is lost to it."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from dashboard_fixtures import NOW, STRONG
from lazyapply_core.cli import app as cli_app
from lazyapply_core.config import load_settings
from lazyapply_core.domain import Job, JobState, Mode
from lazyapply_core.ingest.errors import ParseError
from lazyapply_core.jobs.states import advance
from lazyapply_core.tui import queue as queue_module
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.session import Session, retuned
from lazyapply_core.tui.settings_screen import SettingsChanged
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.tabs.steps import steps
from reload_fixtures import copy_of_example, wait_for
from start_fixtures import KEY, OFFLINE, Machine, Voyage, everything_shown, start, started
from tabs_fixtures import go
from tui_fixtures import drive

STORIES = 8
"""How many the example has."""


@pytest.fixture
def machine(monkeypatch: pytest.MonkeyPatch) -> Machine:
    return Machine(monkeypatch)


@pytest.fixture
def voyage(monkeypatch: pytest.MonkeyPatch) -> Voyage:
    return Voyage(monkeypatch)


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return copy_of_example(tmp_path)


def add_job(session: Session) -> Job:
    return session.jobs.add(
        STRONG, profile_id=session.profile.profile_id, mode=Mode.DEEP, now=NOW, url=None
    )


def state_of(session: Session, job: Job) -> JobState:
    found = session.jobs.get(job.job_id)
    assert found is not None

    return found.state


def test_no_key_and_nothing_cached_counts_the_stories(
    machine: Machine, data: Path, tmp_path: Path
) -> None:
    """Catches a start that dies on the empty key ``init`` writes, one that says the user has
    no story, and one that repeats under Evidence what Settings already says."""
    session = start(load_settings(data, tmp_path / "c"))

    assert (session.evidence, session.saved_stories, session.waiting) == ({}, STORIES, "")
    assert not session.needs.voyage_key
    settings, facts, evidence = steps(session)
    assert (settings.done, facts.done, evidence.done) == (False, True, True)


def test_no_key_with_every_vector_cached_uses_the_stories(
    machine: Machine, voyage: Voyage, data: Path, tmp_path: Path
) -> None:
    """Catches a start that refuses before it looks in the cache: the vectors are on disk."""
    machine.key()
    start(load_settings(data, tmp_path / "c"))
    machine.no_key()

    session = start(load_settings(data, tmp_path / "c"))

    assert len(session.evidence) == session.saved_stories == STORIES
    assert session.waiting == ""
    assert session.deps.store.count(profile_id="dana-levi") == STORIES
    assert voyage.calls == 1


def test_a_provider_that_does_not_answer_is_the_reason(
    machine: Machine, voyage: Voyage, data: Path, tmp_path: Path
) -> None:
    """Catches a refused key or no network closing the app before it opens, and a reason of
    our own in place of the provider's, which is the one that can be acted on."""
    machine.key()
    voyage.down = OFFLINE

    session = start(load_settings(data, tmp_path / "c"))

    assert (session.evidence, session.saved_stories, session.waiting) == ({}, STORIES, OFFLINE)
    assert session.needs.voyage_key


def test_a_file_that_cannot_be_parsed_still_stops_the_start(
    machine: Machine, data: Path, tmp_path: Path
) -> None:
    """Catches a catch-all: a broken file would open as "not in use yet" with no line saying
    which file to fix."""
    (data / "evidence" / "orchid.md").write_text("## no front matter\n")

    with pytest.raises(ParseError):
        start(load_settings(data, tmp_path / "c"))


def test_the_command_opens_with_no_key(
    machine: Machine, data: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a command that still builds every client before the app: a new user's first run
    would end in an error line."""
    seen: list[Session] = []
    monkeypatch.setattr(LazyApplyApp, "run", lambda self, **_: seen.append(self.session))
    options = ["--data-dir", str(data), "--cache-dir", str(tmp_path / "c")]

    result = CliRunner().invoke(cli_app, ["tui", *options])

    assert result.exit_code == 0, result.output
    assert seen[0].saved_stories == STORIES


def test_every_other_command_keeps_its_line(machine: Machine, data: Path, tmp_path: Path) -> None:
    """Catches the leniency leaking out of the app: ``fit`` would run with nothing to search."""
    options = ["--data-dir", str(data), "--cache-dir", str(tmp_path / "c")]

    result = CliRunner().invoke(cli_app, ["fit", str(data / "roles/strong-match.txt"), *options])

    assert result.exit_code == 1
    assert "error: VOYAGE_API_KEY is not set; add it to " in result.output


@pytest.mark.parametrize("missing", ["key", "claude", "wait"])
def test_a_queued_posting_waits_and_never_fails(
    machine: Machine,
    voyage: Voyage,
    data: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    missing: str,
) -> None:
    """Catches a queue that looks only at the evidence: with a key or ``claude`` missing every
    waiting posting would run and be marked failed. The cached case matters: evidence is in use
    there and the key is not."""
    ran: list[Job] = []
    monkeypatch.setattr(queue_module, "run_job", lambda job, *_, **__: ran.append(job))
    machine.key()
    if missing == "wait":
        voyage.down = OFFLINE
    else:
        start(load_settings(data, tmp_path / "c"))  # fills the cache
        machine.no_key() if missing == "key" else machine.has_claude(False)
    app, session = started(data, tmp_path / "c")
    job = add_job(session)
    failed = advance(
        advance(add_job(session), JobState.RUNNING), JobState.FAILED, error="an old error"
    )
    session.jobs.save(failed)

    async def scenario() -> None:
        async with app.run_test(size=(160, 50)) as pilot:
            await pilot.pause(0.2)
            app.queue.resume()
            await pilot.pause(0.1)
            assert app.queue.retry(failed.job_id) is False
            await pilot.pause(0.1)

    drive(scenario)
    assert ran == []
    assert state_of(session, job) is JobState.QUEUED
    assert state_of(session, failed) is JobState.FAILED


def finish(job: Job, *_: Any, **__: Any) -> Job:
    """Stands in for ``run_job``: no model, no renderer."""
    return advance(job, JobState.DOESNT_FIT, verdict="weak")


def test_a_queued_posting_runs_with_only_the_facts_missing(
    machine: Machine,
    voyage: Voyage,
    data: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Catches a queue held by ``ready``: facts stop a new posting, not one already pasted."""
    monkeypatch.setattr(queue_module, "run_job", finish)
    machine.key()
    session = start(load_settings(data, tmp_path / "c"))
    bare = session.profile.model_copy(update={"positions": (), "education": ()})
    app = LazyApplyApp(replace(session, profile=bare))
    job = add_job(session)

    async def scenario() -> None:
        async with app.run_test(size=(160, 50)) as pilot:
            await wait_for(
                pilot, lambda: state_of(session, job) is JobState.DOESNT_FIT, "the posting"
            )

    drive(scenario)


def test_the_queue_starts_when_claude_is_found(
    machine: Machine,
    voyage: Voyage,
    data: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Catches a hand-over that lifts the hold and wakes nobody: the posting would wait for
    the next paste."""
    monkeypatch.setattr(queue_module, "run_job", finish)
    machine.key()
    machine.has_claude(False)
    app, session = started(data, tmp_path / "c")
    job = add_job(session)

    async def scenario() -> None:
        async with app.run_test(size=(160, 50)) as pilot:
            await pilot.pause(0.1)
            assert state_of(session, job) is JobState.QUEUED
            machine.has_claude(True)
            app.post_message(SettingsChanged(session.settings))
            await wait_for(
                pilot, lambda: state_of(session, job) is JobState.DOESNT_FIT, "the posting"
            )

    drive(scenario)


def test_a_wait_ends_when_the_provider_is_back(
    machine: Machine,
    voyage: Voyage,
    data: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Catches ``ctrl+r`` that rereads the form alone, and a runner that says the files are
    the ones it has read: they are, and they were never put to use."""
    monkeypatch.setattr(queue_module, "run_job", finish)
    machine.key()
    voyage.down = OFFLINE
    app, session = started(data, tmp_path / "c")
    job = add_job(session)

    async def scenario() -> None:
        async with app.run_test(size=(160, 50), notifications=True) as pilot:
            await go(pilot, Tab.EVIDENCE)
            await wait_for(pilot, lambda: not app.reloads._running, "the first look")
            assert app.session.waiting == OFFLINE
            assert f"saved; not in use yet: {OFFLINE}" in everything_shown(app)
            voyage.down = ""
            await pilot.press("ctrl+r")
            await wait_for(pilot, lambda: bool(app.session.evidence), "the stories")
            assert app.session.waiting == ""
            await wait_for(
                pilot, lambda: state_of(session, job) is JobState.DOESNT_FIT, "the posting"
            )

    drive(scenario)


def test_a_key_added_while_running_stays_missing_and_claude_does_not(
    machine: Machine, data: Path, tmp_path: Path
) -> None:
    """Catches needs read again from the settings: the tick would be for a key the running
    clients do not have. And ``claude`` never looked for again, which would need a restart
    for nothing."""
    machine.has_claude(False)
    session = start(load_settings(data, tmp_path / "c"))
    machine.key()
    machine.has_claude(True)

    fresh = retuned(session, load_settings(data, tmp_path / "c"))

    assert fresh.settings.voyage_api_key == KEY
    assert not fresh.needs.voyage_key
    assert fresh.needs.claude


def test_no_key_is_ever_shown(machine: Machine, voyage: Voyage, data: Path, tmp_path: Path) -> None:
    """Catches a message or a setting that prints the value it was given."""
    machine.key()
    voyage.down = OFFLINE
    app, _ = started(data, tmp_path / "c")

    async def scenario() -> None:
        async with app.run_test(size=(160, 50), notifications=True) as pilot:
            for tab in Tab:
                await go(pilot, tab)
            await pilot.press("4", "n")
            await pilot.pause()
            text = everything_shown(app)
            assert OFFLINE in text  # the texts were read
            assert KEY not in text

    drive(scenario)
