"""The queue: one worker thread draining queued jobs, oldest first.

One at a time because every job draws on the same Claude Code subscription,
and two pipelines racing for it would finish later than one after the other.
The queue itself is the job folders on disk (``jobs/store.py``); this holds
only what is live -- whether the worker runs, why it is paused, which stage
the running job is in -- and none of it needs to survive a restart.

The loop is ``next_queued`` -> RUNNING -> ``run_job`` -> save, until nothing
is queued or ``hold_reason`` has a reason. That is asked before every posting,
not only when the worker starts: the last story deleted mid-run used to leave
the worker to take the next posting with no evidence and mark it failed. Two
ways to pause besides:

- **The usage limit.** Every waiting job would hit it too, so the running job
  goes back to ``queued`` and the queue pauses with the reason on a banner.
  The owner resumes it once the limit resets; nothing is marked failed.
- **A pause by hand.** Checked between jobs: the running one finishes,
  because stopping a thread mid-call would leave it ``running``.

Quitting is neither: the running job is dropped where it stands and nothing
more is saved (``background.py``), so the next start finds it ``running`` and
runs it again.

Thread rules. ``kick`` runs on the UI thread only, and so does the end of
every worker (``_finished``, posted back as a message), so whether a worker
is live is decided in one thread. A paste that lands just as the worker finds
the queue empty is therefore not stranded: the finish handler kicks again.
The worker talks to the screens only through messages, which any thread may
post.

Two writers, one file. The owner may switch a job's mode (``t``) or edit a
waiting posting (``e``) or remove one (``D``) while the worker saves the same
``job.json``. Every read-then-write of a job goes through one lock, the worker's saves keep a
mode switched meanwhile, and the mode is read when the CV is done -- the only
moment it decides anything -- so a switch mid-run still counts. Taking a job
off the queue and reading its posting happen under the lock too, so an edit
lands wholly before the run or is refused.
"""

from __future__ import annotations

import threading
from datetime import datetime

from textual.message import Message

from lazyapply_core.domain import Job, JobState, Mode, Stage
from lazyapply_core.jobs.run import UsageLimitReached, run_job
from lazyapply_core.jobs.states import advance, annotate
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.tabs.steps import hold_reason

PAUSED_BY_HAND = "queue paused"
"""The banner when the owner pressed ``p``."""


class QueueChanged(Message):
    """A job moved, or the running one reached a new stage."""


class QueueFinished(Message):
    """The worker stopped; posted so the UI thread decides what next."""


class QueueRunner:
    """Owned by the app. ``busy`` while a worker runs."""

    def __init__(self, background: Background, session: Session) -> None:
        self._background = background
        self._session = session
        self.paused_reason: str | None = None
        self.busy = False
        self._stages: dict[str, Stage] = {}
        self._lock = threading.Lock()
        """Held for every read-then-write of a job.json, by the worker and the screens."""

    def use(self, session: Session) -> None:
        """Settings changed: the next job uses ``session``, the running one
        keeps the one it started with. UI thread only."""
        self._session = session

    def stage_of(self, job_id: str) -> Stage | None:
        return self._stages.get(job_id)

    def kick(self) -> None:
        """Start the worker if idle, not paused, and a job is queued. Nothing
        runs while ``hold_reason`` has one: with no evidence every requirement
        would come back a gap and the verdict would be confidently wrong, and
        with no key or no ``claude`` every waiting job would be marked failed.
        Retry and resume pass through here too, and ``use`` keeps the session
        current, so one guard covers them."""
        if self.busy or self.paused_reason is not None or hold_reason(self._session) is not None:
            return
        if self._session.jobs.next_queued(self._session.profile.profile_id) is None:
            return
        self.busy = True
        self._background.run(self._drain)

    def pause(self) -> None:
        self.paused_reason = PAUSED_BY_HAND
        self._background.post(QueueChanged())

    def resume(self) -> None:
        self.paused_reason = None
        self._background.post(QueueChanged())
        self.kick()

    def finished(self) -> None:
        """The worker is done. UI thread only."""
        self.busy = False
        self.kick()

    def set_mode(self, job_id: str, mode: Mode) -> Job | None:
        """Switch a job that has not finished. None once it has: the mode is
        read when the CV is done, and after that it decides nothing."""
        with self._lock:
            job = self._session.jobs.get(job_id)
            if job is None or job.state not in (JobState.QUEUED, JobState.RUNNING):
                return None
            switched = annotate(job, mode=mode)
            self._session.jobs.save(switched)
        self._background.post(QueueChanged())

        return switched

    def edit(self, job_id: str, posting: str, url: str | None) -> bool:
        """Replace a queued job's posting and link. False if it has started:
        the run would no longer match the text on disk. What an earlier run
        read from the old text goes, so the row is not named after it."""
        with self._lock:
            job = self._session.jobs.get(job_id)
            if job is None or job.state is not JobState.QUEUED:
                return False
            self._session.jobs.replace_posting(job_id, posting)
            self._session.jobs.save(
                annotate(job, url=url, title=None, company=None, verdict=None, gaps=(), matches=())
            )
        self._background.post(QueueChanged())

        return True

    def retry(self, job_id: str) -> bool:
        """Put a job that failed or did not fit back in the queue and wake the
        worker. False for any other, and False while the queue is held: the
        worker would never run it, so requeueing would strand the job and drop
        its verdict for nothing. Callers say ``hold_reason`` then. UI thread
        only, like ``kick``.

        The old verdict goes with it, so the row does not show one that may no
        longer hold; the title and link stay, so the row is still recognisable.
        """
        if hold_reason(self._session) is not None:
            return False
        with self._lock:
            job = self._session.jobs.get(job_id)
            if job is None or job.state not in (JobState.FAILED, JobState.DOESNT_FIT):
                return False
            requeued = advance(
                job,
                JobState.QUEUED,
                error=None,
                started_at=None,
                finished_at=None,
                verdict=None,
                gaps=(),
                matches=(),
            )
            self._session.jobs.save(requeued)
        self._background.post(QueueChanged())
        self.kick()

        return True

    def remove(self, job_id: str) -> None:
        """Delete a job that is not running.

        Raises:
            IllegalTransition: it is running.
        """
        with self._lock:
            self._session.jobs.remove(job_id)
        self._background.post(QueueChanged())

    def _drain(self) -> None:
        try:
            while self.paused_reason is None and not self._background.stopping:
                started = self._start_next()
                if started is None:
                    return
                self._run_one(*started)
        finally:
            self._background.post(QueueFinished())

    def _start_next(self) -> tuple[Job, str, Session] | None:
        """Take the oldest queued job, mark it running and read its posting,
        all under the lock, so an edit lands either wholly before or not at all.
        None while the queue is held. The session comes back too: the job must run
        on the one that was checked, and the UI thread may replace it any time."""
        session = self._session
        if hold_reason(session) is not None:
            return None
        jobs = session.jobs
        with self._lock:
            job = jobs.next_queued(session.profile.profile_id)
            if job is None:
                return None
            running = advance(job, JobState.RUNNING, started_at=_stamp())
            jobs.save(running)
            try:
                posting = jobs.posting(job.job_id)
            except OSError as exc:  # the file went, or was rewritten, while it waited
                posting = ""
                running = advance(running, JobState.FAILED, error=f"posting unreadable: {exc}")
                jobs.save(running)
        self._background.post(QueueChanged())

        return running, posting, session

    def _run_one(self, running: Job, posting: str, session: Session) -> None:
        if running.state is not JobState.RUNNING:
            return
        job_id = running.job_id

        def progress(stage: Stage) -> None:
            self._stages[job_id] = stage
            self._background.post(QueueChanged())

        def mode_now() -> Mode:
            latest = session.jobs.get(job_id)

            return latest.mode if latest is not None else running.mode

        try:
            done = run_job(
                running,
                posting,
                profile=session.profile,
                evidence=session.evidence,
                deps=session.deps,
                top_k=session.top_k,
                out_dir=session.out_dir,
                now=datetime.now(),
                progress=progress,
                named=self._save,
                mode_now=mode_now,
            )
        except UsageLimitReached as exc:
            done = advance(running, JobState.QUEUED, started_at=None)
            self.paused_reason = f"usage limit reached ({exc}) — resume once it resets"
        finally:
            self._stages.pop(job_id, None)
        self._save(done)

    def _save(self, job: Job) -> None:
        """Save the worker's record without undoing a mode switched meanwhile."""
        if self._background.stopping:
            return
        with self._lock:
            latest = self._session.jobs.get(job.job_id)
            if latest is not None and latest.mode is not job.mode:
                job = annotate(job, mode=latest.mode)
            self._session.jobs.save(job)
        self._background.post(QueueChanged())


def _stamp() -> str:
    return datetime.now().isoformat(timespec="seconds")
