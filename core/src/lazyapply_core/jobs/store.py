"""Job folders on disk: the pasted posting, as pasted, and its record.

```
jobs/<YYYY-MM-DD-HHMM>-<4 hex>/
  posting.txt     exactly what was pasted
  job.json        the Job
```

One folder per job, like ``out/`` has one per application, so a job can be
read, copied or deleted by hand. Both files are written atomically: the queue
worker saves a job while the screen lists them.

The short id is a counter within the minute, not random: folder names then
sort in paste order, which is the order the queue runs in, even for two pastes
in one minute. Only the UI thread adds jobs, so the counter needs no lock;
``mkdir`` refusing an existing folder covers the rest.

A folder whose ``job.json`` cannot be read is skipped by every listing and
never deleted: it holds a posting someone pasted, and a person can repair it.

The folder's name is the job's id, whatever its ``job.json`` says. A folder
copied by hand carries the original's id inside, and believing it gave two
jobs one id: the dashboard cannot list that, and saving one wrote the other.
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from lazyapply_core.atomic import write_text_atomic
from lazyapply_core.domain import Job, JobState, Mode
from lazyapply_core.jobs.states import IllegalTransition, advance

POSTING_FILE = "posting.txt"
JOB_FILE = "job.json"

_COUNTER = re.compile(r"-([0-9a-f]{4,})$")
"""The short id ending a folder name. A copy made by hand ("... copy") has none."""


class JobStore:
    """The jobs under one directory, filtered by profile on every read."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def add(
        self,
        posting: str,
        *,
        profile_id: str,
        mode: Mode,
        now: datetime,
        url: str | None = None,
    ) -> Job:
        """Keep ``posting`` as a new queued job, with its link if it has one."""
        folder = self._claim(now)
        job = Job(
            job_id=folder.name,
            profile_id=profile_id,
            mode=mode,
            state=JobState.QUEUED,
            created_at=now.isoformat(timespec="seconds"),
            url=url,
        )
        write_text_atomic(folder / POSTING_FILE, posting)
        self.save(job)

        return job

    def get(self, job_id: str) -> Job | None:
        """The job, or None when its folder is gone or its record unreadable."""
        try:
            job = Job.model_validate_json((self._directory / job_id / JOB_FILE).read_text())
        except (OSError, ValueError, ValidationError):
            return None

        return job.model_copy(update={"job_id": job_id})

    def jobs(self, profile_id: str) -> tuple[Job, ...]:
        """This profile's readable jobs, newest first."""
        found = [job for job in self._all() if job.profile_id == profile_id]

        return tuple(reversed(found))

    def next_queued(self, profile_id: str) -> Job | None:
        """This profile's oldest queued job: the one the queue runs next."""
        queued = (
            job
            for job in self._all()
            if job.profile_id == profile_id and job.state is JobState.QUEUED
        )

        return next(queued, None)

    def posting(self, job_id: str) -> str:
        """The posting as pasted.

        Raises:
            OSError: the file is gone, or is no longer UTF-8 text because
                something else rewrote it. One type, so one guard is enough.
        """
        try:
            return (self._directory / job_id / POSTING_FILE).read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise OSError(f"{POSTING_FILE} is not UTF-8 text") from exc

    def replace_posting(self, job_id: str, posting: str) -> None:
        """Overwrite the pasted text. Whether the job may still change is the
        caller's check: only a queued job has not been read yet."""
        write_text_atomic(self._directory / job_id / POSTING_FILE, posting)

    def save(self, job: Job) -> None:
        write_text_atomic(self._directory / job.job_id / JOB_FILE, job.model_dump_json(indent=2))

    def remove(self, job_id: str) -> None:
        """Delete the job's own folder, and nothing outside it.

        While a queue is live, call ``QueueRunner.remove``: its lock keeps the
        worker from starting the job between the check and the delete.

        Raises:
            IllegalTransition: the job is running.
        """
        job = self.get(job_id)
        if job is not None and job.state is JobState.RUNNING:
            raise IllegalTransition("this posting is running; remove it once it has finished")
        shutil.rmtree(self._directory / job_id, ignore_errors=True)

    def requeue_running(self, profile_id: str) -> int:
        """Put back to ``queued`` every job left ``running``. Returns how many.

        Called at start-up: nothing is running yet, so a ``running`` job is one
        the last process died in the middle of.
        """
        stuck = [
            job
            for job in self._all()
            if job.profile_id == profile_id and job.state is JobState.RUNNING
        ]
        for job in stuck:
            self.save(advance(job, JobState.QUEUED, started_at=None))

        return len(stuck)

    def _all(self) -> list[Job]:
        """Every readable job, oldest first (folder names sort by paste)."""
        if not self._directory.is_dir():
            return []
        folders = sorted(p for p in self._directory.iterdir() if p.is_dir())
        readable = (self.get(folder.name) for folder in folders)

        return [job for job in readable if job is not None]

    def _claim(self, now: datetime) -> Path:
        prefix = f"{now:%Y-%m-%d-%H%M}"
        self._directory.mkdir(parents=True, exist_ok=True)
        taken = [p.name for p in self._directory.glob(f"{prefix}-*")]
        counters = (_COUNTER.search(name) for name in taken)
        number = 1 + max((int(found[1], 16) for found in counters if found), default=0)
        while True:
            folder = self._directory / f"{prefix}-{number:04x}"
            try:
                folder.mkdir()
            except FileExistsError:
                number += 1
                continue

            return folder
