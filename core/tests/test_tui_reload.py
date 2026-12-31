"""A save reaches the running app: the profile and evidence are reread off the UI thread, a
new session is handed to everything that starts work, and nothing already running changes."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from dashboard_fixtures import Harness
from evidence_fixtures import add_templated
from lazyapply_core.domain import EvidenceKind
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.ingest.errors import ParseError
from lazyapply_core.store import StoreError
from lazyapply_core.tui import reload as reload_module
from lazyapply_core.tui.reload import (
    ReloadFailed,
    ReloadRunner,
    count_saved,
    files_seen,
    reloaded,
)
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.tabs.needs import Needs
from profile_fixtures import edit_file, on_disk
from reload_fixtures import FakeBackground, copy_of_example, embedded

NEW_ID = "ev_northwind__design-system-rebuild"


def test_reloaded_holds_the_new_story_and_embeds_only_it(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a reload that rebuilds the embedder or bypasses its cache: every
    story would be sent to the provider again for one edit, which is a paid call
    per save."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    before = embedded(harness)
    add_templated(harness.session.settings.profile_path)

    fresh = reloaded(harness.session)

    assert NEW_ID in fresh.evidence and NEW_ID not in harness.session.evidence
    assert embedded(harness) - before == 1
    assert fresh.deps.embedder is harness.session.deps.embedder
    assert fresh.deps.store is not harness.session.deps.store
    assert fresh.deps.cvs is harness.session.deps.cvs


def test_reloaded_reads_the_profile_again(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a reload that rereads only the evidence: a changed headline would
    be saved and never used."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    edit_file(harness.session.settings.profile_path, headline="Staff Engineer")

    assert reloaded(harness.session).profile.headline == "Staff Engineer"


def test_with_a_server_the_reload_ingests_into_the_existing_store(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a reload that builds a second store on a server: the points the
    owner ingested would be left behind and a new empty one searched."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    calls: list[object] = []
    monkeypatch.setattr(reload_module, "uses_server", lambda settings, fake: True)
    monkeypatch.setattr(
        reload_module, "ingest", lambda settings, *, embedder, store: calls.append(store)
    )

    fresh = reloaded(harness.session)

    assert calls == [harness.session.deps.store]
    assert fresh.deps.store is harness.session.deps.store


def test_with_no_evidence_nothing_is_embedded(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a reload that opens a store over zero files: the ingest refuses
    an empty folder, and the owner who deleted their last story would be told
    the save failed."""
    data = copy_of_example(tmp_path)
    harness = Harness(seeded_cache, data)
    for each in (data / "evidence").glob("*.md"):
        each.unlink()
    before = embedded(harness)

    fresh = reloaded(harness.session)

    assert fresh.evidence == {}
    assert embedded(harness) == before
    assert fresh.deps.store is harness.session.deps.store


def test_a_broken_file_is_an_error_not_a_half_reload(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a reload that returns the files it could read: the queue would run
    on a profile and evidence that never met."""
    data = copy_of_example(tmp_path)
    harness = Harness(seeded_cache, data)
    (data / "evidence" / "orchid.md").write_text("## no front matter\n")

    with pytest.raises(ParseError):
        reloaded(harness.session)


def test_requests_during_a_run_become_exactly_one_more_run(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a runner that starts a thread per save (three embeddings of one
    folder racing), and one that drops the last save because a run was going."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    session = harness.session
    background = FakeBackground()
    runner = ReloadRunner(background, session)  # type: ignore[arg-type]  # records instead of threading
    path = session.settings.profile_path

    edit_file(path, headline="one")
    runner.request(session)
    for headline in ("two", "three", "four"):
        edit_file(path, headline=headline)
        runner.request(session)
    assert len(background.waiting) == 1

    runner.finished(session)
    assert len(background.waiting) == 2
    runner.finished(session)
    assert len(background.waiting) == 2


def test_a_request_over_files_already_read_does_nothing(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a runner that reloads on every return from the editor: the screen
    posts one each time, and an owner who looked and changed nothing would wait
    for an embedding pass."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    background = FakeBackground()
    runner = ReloadRunner(background, harness.session)  # type: ignore[arg-type]  # records instead of threading

    runner.request(harness.session)

    assert background.waiting == []


def _failing(error: Exception) -> object:
    def boom(session: object) -> object:
        raise error

    return boom


@pytest.mark.parametrize(
    "error", [EmbeddingError("no key"), StoreError("down"), RuntimeError("boom")]
)
def test_any_failure_is_reported_and_the_runner_is_not_wedged(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """Catches a worker that lets an unexpected exception end its thread: nothing is
    posted, the runner stays "running" for good, and every later save only sets a flag
    nobody reads. Also an embedding or store failure that is not reported to the owner."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    session = harness.session
    background = FakeBackground()
    runner = ReloadRunner(background, session)  # type: ignore[arg-type]  # records instead of threading
    monkeypatch.setattr(reload_module, "reloaded", _failing(error))
    edit_file(session.settings.profile_path, headline="one")

    runner.request(session)
    background.waiting[0]()

    assert isinstance(background.posted[0], ReloadFailed)
    assert str(error) in background.posted[0].text
    runner.failed(session)
    edit_file(session.settings.profile_path, headline="two")
    runner.request(session)
    assert len(background.waiting) == 2


def test_the_same_files_are_tried_again_after_a_failure(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a runner that remembers a failed read as read: the provider comes back,
    the owner saves again with nothing new to write, and nothing is ever retried."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    session = harness.session
    background = FakeBackground()
    runner = ReloadRunner(background, session)  # type: ignore[arg-type]  # records instead of threading
    monkeypatch.setattr(reload_module, "reloaded", _failing(EmbeddingError("offline")))
    edit_file(session.settings.profile_path, headline="one")
    runner.request(session)
    background.waiting[0]()
    runner.failed(session)

    runner.request(session)

    assert len(background.waiting) == 2


def test_an_unreadable_file_changes_the_digest_and_does_not_raise(
    tmp_path: Path, seeded_cache: Path
) -> None:
    """Catches a digest that dies on a file that vanished or cannot be read: a focus
    check on the UI thread would crash the app, and a vanished file must still count as a
    change."""
    harness = Harness(seeded_cache, copy_of_example(tmp_path))
    settings = harness.session.settings
    before = files_seen(settings)

    settings.profile_path.unlink()

    assert files_seen(settings) != before


NO_KEY = Needs(voyage_key=False)


def not_in_use(tmp_path: Path, cache: Path, **changes: object) -> Session:
    """A session with stories saved and none of them searchable."""
    session = Harness(cache, copy_of_example(tmp_path)).session

    return replace(session, evidence={}, saved_stories=8, **changes)  # type: ignore[arg-type]  # the caller names the fields


def refuse(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    def boom(settings: object, **_: object) -> object:
        raise error

    monkeypatch.setattr(reload_module, "open_store", boom)


@pytest.mark.parametrize("error", [EmbeddingError("offline"), StoreError("down")])
def test_with_nothing_in_use_the_profile_is_taken_all_the_same(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """Catches the old rule, both or neither, on a new user who is offline: they save their
    first job and Facts still says there is none."""
    session = not_in_use(tmp_path, seeded_cache)
    refuse(monkeypatch, error)
    edit_file(session.settings.profile_path, headline="Staff Engineer")
    add_templated(session.settings.profile_path)

    fresh = reloaded(session)

    assert fresh.profile.headline == "Staff Engineer"
    assert (fresh.evidence, fresh.saved_stories, fresh.waiting) == ({}, 9, str(error))


def test_with_stories_in_use_a_failure_still_brings_the_facts(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches facts thrown away with the stories: a job is saved, one story cannot be loaded,
    and Facts still says there is no job. Also catches the stories in use dropped with it."""
    session = Harness(seeded_cache, copy_of_example(tmp_path)).session
    refuse(monkeypatch, EmbeddingError("offline"))
    edit_file(session.settings.profile_path, headline="Staff Engineer")

    fresh = reloaded(session)

    assert fresh.profile.headline == "Staff Engineer"
    assert (fresh.evidence, fresh.deps, fresh.waiting) == (
        session.evidence,
        session.deps,
        "offline",
    )


@pytest.mark.parametrize("company", ["Harbor Pay", None], ids=["renamed", "deleted"])
def test_facts_that_leave_a_story_in_use_without_its_job_are_not_taken(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch, company: str | None
) -> None:
    """Catches new facts paired with any old stories: a story whose job is gone from the
    profile stops every CV that cites it."""
    session = Harness(seeded_cache, copy_of_example(tmp_path)).session
    refuse(monkeypatch, EmbeddingError("offline"))
    path = session.settings.profile_path
    first, *rest = on_disk(path)["positions"]
    edit_file(path, positions=[{**first, "company": company}, *rest] if company else rest)

    with pytest.raises(EmbeddingError):
        reloaded(session)


def test_project_stories_need_no_job(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a check that asks every story for a job: someone with only side projects saves
    their first job, and it is the one that would stay unused."""
    session = Harness(seeded_cache, copy_of_example(tmp_path)).session
    projects = {k: v for k, v in session.evidence.items() if v.kind is EvidenceKind.PROJECT}
    assert projects
    before = session.profile.model_copy(update={"positions": (), "education": ()})
    session = replace(session, evidence=projects, profile=before)
    refuse(monkeypatch, EmbeddingError("offline"))

    assert reloaded(session).profile.positions


def test_with_no_key_the_new_count_is_taken_and_nothing_waits(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the missing key told twice, once by Settings and once as Evidence's reason."""
    session = not_in_use(tmp_path, seeded_cache, needs=NO_KEY)
    refuse(monkeypatch, EmbeddingError("VOYAGE_API_KEY is not set"))
    add_templated(session.settings.profile_path)

    fresh = reloaded(session)

    assert (fresh.saved_stories, fresh.waiting) == (9, "")


def test_a_success_ends_the_wait(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a reason that outlives its cause."""
    session = not_in_use(tmp_path, seeded_cache, waiting="offline")

    fresh = reloaded(session)

    assert (len(fresh.evidence), fresh.saved_stories, fresh.waiting) == (8, 8, "")


def test_a_file_that_cannot_be_read_counts_as_one(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a broken first story shown as "no story yet" to the person who wrote it."""
    session = not_in_use(tmp_path, seeded_cache)
    folder = session.settings.evidence_dir
    whole = count_saved(folder)
    (folder / "broken.md").write_text("## no front matter\n")

    fresh = reloaded(session)

    assert (whole, count_saved(folder)) == (8, 9)
    assert fresh.saved_stories == 9
    assert "broken.md" in fresh.waiting


@pytest.mark.parametrize("when", ["at the start", "after a run"])
def test_the_same_files_are_tried_again_while_a_session_waits(
    tmp_path: Path, seeded_cache: Path, when: str
) -> None:
    """Catches a runner that has "read" files nobody could use: they do not change when the
    network comes back, so nothing would ever try them again."""
    waiting = not_in_use(tmp_path, seeded_cache, waiting="offline")
    first = waiting if when == "at the start" else replace(waiting, waiting="")
    background = FakeBackground()
    runner = ReloadRunner(background, first)  # type: ignore[arg-type]  # records instead of threading
    if when == "after a run":
        edit_file(waiting.settings.profile_path, headline="one")
        runner.request(first)
        runner.finished(waiting)
        background.waiting.clear()

    runner.request(waiting)
    runner.request(waiting)

    assert len(background.waiting) == 1
    runner.finished(replace(waiting, waiting=""))
    runner.request(waiting)
    assert len(background.waiting) == 1
