"""Jobs on disk: one folder per pasted posting, and nothing ever lost."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from shutil import copytree

import pytest

from lazyapply_core.domain import JobState, Mode
from lazyapply_core.jobs.states import IllegalTransition, advance
from lazyapply_core.jobs.store import JobStore

NOW = datetime(2026, 12, 16, 20, 53)


def test_a_pasted_posting_is_kept_exactly(tmp_path: Path) -> None:
    """Catches a store that strips or re-encodes what was pasted: trailing
    spaces and non-ASCII text are part of the posting the requirements were
    extracted from, and a changed posting misses every cache."""
    store = JobStore(tmp_path / "jobs")
    pasted = "Senior Engineer — Zürich   \n\n  remote ok  \n"

    job = store.add(pasted, profile_id="dana", mode=Mode.DEEP, now=NOW)

    assert store.posting(job.job_id) == pasted
    assert store.get(job.job_id) == job
    assert job.state is JobState.QUEUED


def test_jobs_are_newest_first_and_the_queue_oldest_first(tmp_path: Path) -> None:
    """Catches the two orders confused: the dashboard lists newest first,
    but the queue must run in paste order, or the first posting waits
    behind every later one."""
    store = JobStore(tmp_path / "jobs")
    first = store.add("one", profile_id="dana", mode=Mode.DEEP, now=NOW)
    second = store.add("two", profile_id="dana", mode=Mode.QUICK, now=NOW + timedelta(minutes=1))

    assert [job.job_id for job in store.jobs("dana")] == [second.job_id, first.job_id]
    queued = store.next_queued("dana")
    assert queued is not None
    assert queued.job_id == first.job_id


def test_two_pastes_in_one_minute_are_two_jobs(tmp_path: Path) -> None:
    """Catches a folder name made from the minute alone: a second paste in
    the same minute would overwrite the first."""
    store = JobStore(tmp_path / "jobs")
    first = store.add("one", profile_id="dana", mode=Mode.DEEP, now=NOW)
    second = store.add("two", profile_id="dana", mode=Mode.DEEP, now=NOW)

    assert first.job_id != second.job_id
    assert len(store.jobs("dana")) == 2
    queued = store.next_queued("dana")
    assert queued is not None
    assert queued.job_id == first.job_id


def test_jobs_of_another_profile_are_not_listed(tmp_path: Path) -> None:
    """Catches a dashboard that shows, and a queue that runs, another
    profile's postings against the loaded profile's evidence."""
    store = JobStore(tmp_path / "jobs")
    store.add("theirs", profile_id="other", mode=Mode.DEEP, now=NOW)

    assert store.jobs("dana") == ()
    assert store.next_queued("dana") is None


def test_running_jobs_go_back_to_queued(tmp_path: Path) -> None:
    """Catches a job left ``running`` forever after a quit or a crash: no
    worker would ever pick it up again, and the posting is as good as lost."""
    store = JobStore(tmp_path / "jobs")
    job = store.add("one", profile_id="dana", mode=Mode.DEEP, now=NOW)
    store.save(advance(job, JobState.RUNNING, started_at=NOW.isoformat()))

    assert store.requeue_running("dana") == 1

    back = store.get(job.job_id)
    assert back is not None
    assert back.state is JobState.QUEUED
    assert store.next_queued("dana") == back


def test_a_running_job_cannot_be_removed(tmp_path: Path) -> None:
    """Catches deleting the folder of the job the worker is writing to,
    which would then recreate half of it, or crash."""
    store = JobStore(tmp_path / "jobs")
    job = store.add("one", profile_id="dana", mode=Mode.DEEP, now=NOW)
    store.save(advance(job, JobState.RUNNING))

    with pytest.raises(IllegalTransition):
        store.remove(job.job_id)

    assert store.get(job.job_id) is not None


def test_remove_deletes_only_the_job_folder(tmp_path: Path) -> None:
    """Catches a remove that reaches outside its own folder: the spec says
    nothing in ``out/`` or ``.cache/`` is ever touched."""
    store = JobStore(tmp_path / "jobs")
    keep = store.add("keep", profile_id="dana", mode=Mode.DEEP, now=NOW)
    gone = store.add("gone", profile_id="dana", mode=Mode.DEEP, now=NOW)
    exported = tmp_path / "out" / "acme" / "Dana Levi.pdf"
    exported.parent.mkdir(parents=True)
    exported.write_bytes(b"%PDF-")

    store.remove(gone.job_id)

    assert store.get(gone.job_id) is None
    assert store.get(keep.job_id) is not None
    assert exported.exists()


def test_a_corrupt_job_file_is_skipped_not_deleted(tmp_path: Path) -> None:
    """Catches a listing that crashes on one bad file (the dashboard would
    never open again) or that cleans it up (taking the pasted posting with
    it)."""
    store = JobStore(tmp_path / "jobs")
    job = store.add("one", profile_id="dana", mode=Mode.DEEP, now=NOW)
    folder = tmp_path / "jobs" / job.job_id
    (folder / "job.json").write_text("{not json")

    assert store.jobs("dana") == ()
    assert (folder / "posting.txt").read_text() == "one"


def test_a_posting_keeps_its_link(tmp_path: Path) -> None:
    """Catches the link dropped between the paste box and ``job.json``: the
    owner pastes the text, and the link is the only way back to the post."""
    store = JobStore(tmp_path / "jobs")
    link = "https://www.linkedin.com/jobs/view/4012345678/"

    job = store.add("posting", profile_id="dana", mode=Mode.DEEP, now=NOW, url=link)

    assert store.get(job.job_id) == job
    assert job.url == link


def test_an_edited_posting_replaces_the_old_text_exactly(tmp_path: Path) -> None:
    """Catches an edit appended to, or re-encoded from, the original: the
    queue extracts requirements from exactly this text."""
    store = JobStore(tmp_path / "jobs")
    job = store.add("old text", profile_id="dana", mode=Mode.DEEP, now=NOW)

    store.replace_posting(job.job_id, "new — text  \n")

    assert store.posting(job.job_id) == "new — text  \n"


def test_a_copied_job_folder_is_its_own_job(tmp_path: Path) -> None:
    """Catches the id read from ``job.json`` and not from the folder: a folder
    copied by hand gave two jobs one id, which closed the dashboard, and
    saving the copy would have overwritten the original."""
    store = JobStore(tmp_path / "jobs")
    job = store.add("one", profile_id="dana", mode=Mode.DEEP, now=NOW)
    copy = f"{job.job_id} copy"
    copytree(tmp_path / "jobs" / job.job_id, tmp_path / "jobs" / copy)

    assert {found.job_id for found in store.jobs("dana")} == {job.job_id, copy}

    copied = store.get(copy)
    assert copied is not None
    store.save(advance(copied, JobState.RUNNING))
    assert store.get(job.job_id) == job


def test_a_paste_works_beside_a_copied_folder(tmp_path: Path) -> None:
    """Catches the minute's counter parsing every folder name as hex: Finder's
    "... copy" is not one, and the next paste closed the app."""
    store = JobStore(tmp_path / "jobs")
    job = store.add("one", profile_id="dana", mode=Mode.DEEP, now=NOW)
    copytree(tmp_path / "jobs" / job.job_id, tmp_path / "jobs" / f"{job.job_id} copy")

    added = store.add("two", profile_id="dana", mode=Mode.DEEP, now=NOW)

    assert added.job_id.endswith("-0002")


def test_a_posting_that_is_not_utf8_is_unreadable_not_a_crash(tmp_path: Path) -> None:
    """Catches ``UnicodeDecodeError`` leaving the store: it is a ``ValueError``,
    so no caller guarding a file read with ``OSError`` caught it."""
    store = JobStore(tmp_path / "jobs")
    job = store.add("one", profile_id="dana", mode=Mode.DEEP, now=NOW)
    (tmp_path / "jobs" / job.job_id / "posting.txt").write_bytes("Zürich".encode("latin-1"))

    with pytest.raises(OSError, match="not UTF-8"):
        store.posting(job.job_id)
