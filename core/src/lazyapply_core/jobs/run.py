"""One job through the pipeline: fit, a CV when it fits, export in quick mode.

The worker's whole job, as a function it calls once per posting. It returns
the next record and writes nothing but what the service and the export write;
saving the record is the caller's, so the state machine is visible in one
place (the worker) and this stays testable with no store.

Failures split four ways, and the split is the point:

- **The usage limit** is raised, not recorded. Every waiting job would hit it
  too, so it is the queue that must stop, not this job that must fail. The
  stage errors wrap the CLI's ``UsageLimitError``, so it is looked for along
  the whole ``__cause__`` / ``__context__`` chain, not just at the top.
- **A model that is gone** is raised for the same reason: every posting would
  fail on it until another is chosen on Settings.
- **A user error** (``USER_ERRORS``, a ``ClaudeCodeError``) fails the job
  with its own sentence, which already says what to do.
- **Anything else** fails the job too -- one bug must not stop the queue --
  but keeps its type name, the only clue to what went wrong.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from lazyapply_core.applications import export_cv
from lazyapply_core.domain import (
    Evidence,
    Job,
    JobMatch,
    JobState,
    Mode,
    Profile,
    Progress,
    Stage,
    Verdict,
    no_progress,
)
from lazyapply_core.home import require_writable
from lazyapply_core.jobs.states import IllegalTransition, advance, annotate
from lazyapply_core.llm.base import ClaudeCodeError, ModelUnavailable, UsageLimitError
from lazyapply_core.service import USER_ERRORS, Deps, FitCheck, check_fit, generate_cv
from lazyapply_core.service.stored import current_cv


def _unnoticed(job: Job) -> None:
    """The default ``named``: nobody is listening."""


class UsageLimitReached(Exception):
    """The subscription limit stopped this job. Carries the CLI's message."""


class ModelGone(Exception):
    """Claude does not offer the model a job is set to. Carries the sentence that names it."""


def run_job(
    job: Job,
    posting: str,
    *,
    profile: Profile,
    evidence: dict[str, Evidence],
    deps: Deps,
    top_k: int,
    out_dir: Path,
    now: datetime,
    progress: Progress = no_progress,
    named: Callable[[Job], None] = _unnoticed,
    mode_now: Callable[[], Mode] | None = None,
) -> Job:
    """Run a ``running`` job to DOESNT_FIT, READY, EXPORTED or FAILED.

    ``named`` gets the still-running job with its title and company as soon
    as the fit check has read them, before the minute of writing a CV, so a
    caller can save it and show which role is being worked on.

    ``mode_now`` is asked for the mode once the CV exists, which is the only
    moment the mode decides anything; the owner may switch a running posting
    between deep and quick. Without it, the job's own mode is used.

    Raises:
        UsageLimitReached: the limit was hit; ``job`` is left for the caller
            to put back in the queue.
        ModelGone: the same, for a model Claude does not offer.
    """
    known: dict[str, Any] = {}
    try:
        if job.mode is Mode.QUICK:
            require_writable(out_dir)  # before the model calls: its export is certain to need it
        check = check_fit(
            posting, profile=profile, evidence=evidence, deps=deps, top_k=top_k, progress=progress
        )
        report = check.report
        known = {
            "title": check.role.title,
            "company": check.role.company,
            "verdict": report.verdict.value,
            "gaps": report.gaps,
        }
        named(annotate(job, title=check.role.title, company=check.role.company))
        if report.verdict is not Verdict.GENERATE:
            return advance(
                job, JobState.DOESNT_FIT, finished_at=_stamp(), matches=_matches(check), **known
            )

        result = generate_cv(check, deps=deps, now=f"{now:%Y-%m}", progress=progress)
        mode = mode_now() if mode_now is not None else job.mode
        ready = advance(
            job,
            JobState.READY,
            plan_key=result.plan_key,
            finished_at=_stamp(),
            mode=mode,
            **known,
        )
        if mode is Mode.DEEP:
            return ready

        return export_job(ready, profile=profile, deps=deps, out_dir=out_dir, progress=progress)
    except Exception as exc:
        stopper = _stopper(exc)
        if isinstance(stopper, UsageLimitError):
            raise UsageLimitReached(str(stopper)) from exc
        if stopper is not None:
            raise ModelGone(str(stopper)) from exc
        failed = advance(job, JobState.FAILED, error=_one_line(exc), finished_at=_stamp(), **known)

        return failed


def export_job(
    job: Job, *, profile: Profile, deps: Deps, out_dir: Path, progress: Progress = no_progress
) -> Job:
    """Write the live version of the job's CV to ``out/``; EXPORTED.

    Raises:
        RevisionRefused: the stored CV is gone from ``.cache/``.
        HomeError: ``out_dir`` cannot be written to.
        IllegalTransition: the job has no CV.
    """
    if job.plan_key is None:
        raise IllegalTransition(f"job {job.job_id} has no CV to export")
    require_writable(out_dir)
    progress(Stage.EXPORTING)
    stored = current_cv(job.plan_key, deps=deps, profile_id=profile.profile_id)
    path = export_cv(stored, profile_name=profile.name, out_dir=out_dir, url=job.url)
    exported = advance(
        job, JobState.EXPORTED, exported_version=stored.version, exported_path=str(path)
    )

    return exported


def _matches(check: FitCheck) -> tuple[JobMatch, ...]:
    """Each requirement beside its judgment; the report is already in role order."""
    requirements = {item.id: item for item in check.role.requirements}

    return tuple(
        JobMatch(requirement=requirements[match.requirement_id], match=match)
        for match in check.report.matches
    )


def _stopper(exc: BaseException) -> UsageLimitError | ModelUnavailable | None:
    """What in ``exc``'s chain would stop every other posting too, or None."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        if isinstance(current, UsageLimitError | ModelUnavailable):
            return current
        seen.add(id(current))
        current = current.__cause__ or current.__context__

    return None


def _one_line(exc: Exception) -> str:
    lines = str(exc).strip().splitlines()
    message = lines[0] if lines else type(exc).__name__
    if isinstance(exc, (*USER_ERRORS, ClaudeCodeError)):
        return message

    return f"{type(exc).__name__}: {message}"


def _stamp() -> str:
    return datetime.now().isoformat(timespec="seconds")
