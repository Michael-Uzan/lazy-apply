"""The queue: one worker thread draining queued jobs, oldest first.

One at a time because every job draws on the same Claude Code subscription,
and two pipelines racing for it would finish later than one after the other.
The queue itself is the job folders on disk (``jobs/store.py``); this holds
only what is live -- whether the worker runs, why it is paused, which stage
the running job is in -- and none of it needs to survive a restart.

The loop is ``next_queued`` -> RUNNING -> ``run_job`` -> save, until nothing
is queued. Two ways out besides an empty queue:

- **The usage limit.** Every waiting job would hit it too, so the running job
  goes back to ``queued`` and the queue pauses with the reason on a banner.
  The owner resumes it once the limit resets; nothing is marked failed.
- **A pause by hand.** Checked between jobs: the running one finishes,
  because stopping a thread mid-call would leave it ``running``.

Thread rules. ``kick`` runs on the UI thread only, and so does the end of
every worker (``_finished``, posted back as a message), so whether a worker
is live is decided in one thread. A paste that lands just as the worker finds
the queue empty is therefore not stranded: the finish handler kicks again.
The worker talks to the screens only through ``QueueChanged`` messages, which
Textual lets any thread post.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from textual.message import Message

from lazyapply_core.domain import Job, JobState, Stage
from lazyapply_core.jobs.run import UsageLimitReached, run_job
from lazyapply_core.jobs.states import advance
from lazyapply_core.tui.session import Session

if TYPE_CHECKING:
    from textual.app import App

PAUSED_BY_HAND = "queue paused"
"""The banner when the owner pressed ``p``."""


class QueueChanged(Message):
    """A job moved, or the running one reached a new stage."""


class QueueFinished(Message):
    """The worker stopped; posted so the UI thread decides what next."""


class QueueRunner:
    """Owned by the app. ``busy`` while a worker runs."""

    def __init__(self, app: App[None], session: Session) -> None:
        self._app = app
        self._session = session
        self.paused_reason: str | None = None
        self.busy = False
        self._stages: dict[str, Stage] = {}

    def stage_of(self, job_id: str) -> Stage | None:
        return self._stages.get(job_id)

    def kick(self) -> None:
        """Start the worker if idle, not paused, and a job is queued."""
        if self.busy or self.paused_reason is not None:
            return
        if self._session.jobs.next_queued(self._session.profile.profile_id) is None:
            return
        self.busy = True
        self._app.run_worker(self._drain, thread=True, exclusive=True, group="queue")

    def pause(self) -> None:
        self.paused_reason = PAUSED_BY_HAND
        self._app.post_message(QueueChanged())

    def resume(self) -> None:
        self.paused_reason = None
        self._app.post_message(QueueChanged())
        self.kick()

    def finished(self) -> None:
        """The worker is done. UI thread only."""
        self.busy = False
        self.kick()

    def _drain(self) -> None:
        try:
            while self.paused_reason is None:
                job = self._session.jobs.next_queued(self._session.profile.profile_id)
                if job is None:
                    return
                self._run_one(job)
        finally:
            self._app.post_message(QueueFinished())

    def _run_one(self, job: Job) -> None:
        jobs = self._session.jobs
        running = advance(job, JobState.RUNNING, started_at=_stamp())
        jobs.save(running)
        self._app.post_message(QueueChanged())

        def progress(stage: Stage) -> None:
            self._stages[job.job_id] = stage
            self._app.post_message(QueueChanged())

        def named(known: Job) -> None:
            jobs.save(known)
            self._app.post_message(QueueChanged())

        try:
            done = run_job(
                running,
                jobs.posting(job.job_id),
                profile=self._session.profile,
                evidence=self._session.evidence,
                deps=self._session.deps,
                top_k=self._session.top_k,
                out_dir=self._session.settings.out_dir,
                now=datetime.now(),
                progress=progress,
                named=named,
            )
        except UsageLimitReached as exc:
            done = advance(running, JobState.QUEUED, started_at=None)
            self.paused_reason = f"usage limit reached ({exc}) — resume once it resets"
        except OSError as exc:  # the job folder went while it waited
            done = advance(running, JobState.FAILED, error=f"posting unreadable: {exc}")
        finally:
            self._stages.pop(job.job_id, None)
        jobs.save(done)
        self._app.post_message(QueueChanged())


def _stamp() -> str:
    return datetime.now().isoformat(timespec="seconds")
