"""A pasted posting waiting for, going through, or done with the pipeline.

The TUI's queue lives on disk so a quit or a crash loses nothing (spec, "Jobs
on disk"); this is the record kept beside each posting. It holds what the
dashboard needs to name and sort a job without rereading any cache -- title
and company once extracted, the verdict and gaps once judged, the plan key
once a CV exists -- and nothing the stores already own. The stage a running
job is in is deliberately absent: it is shown live and goes stale the moment
the process stops.

``matches`` looks like an exception and is not: no store can give a fit result
back for free. Judging is cached by its exact prompt, so asking again costs an
embedding call, and after an edit to the evidence a model call too, which
could answer differently from the verdict shown beside it.

Which state may follow which is ``jobs/states.py``'s business, not this
type's: a frozen model is changed only through ``advance``.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from lazyapply_core.domain.fit import RequirementMatch
from lazyapply_core.domain.role import Requirement


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DOESNT_FIT = "doesnt_fit"
    """The verdict was SKIP or BORDERLINE; ``verdict`` says which."""
    READY = "ready"
    """Deep mode: a CV exists and nothing is written to ``out/`` yet."""
    EXPORTED = "exported"
    FAILED = "failed"


class Mode(StrEnum):
    """When the PDF reaches ``out/``: straight away, or after review."""

    QUICK = "quick"
    DEEP = "deep"


class JobMatch(BaseModel):
    """One requirement with its judgment, so showing it needs no role cache."""

    model_config = ConfigDict(frozen=True)

    requirement: Requirement
    match: RequirementMatch


class Job(BaseModel):
    model_config = ConfigDict(frozen=True)

    job_id: str
    """Also the folder name: ``<YYYY-MM-DD-HHMM>-<4 hex>``, so it sorts by paste."""
    profile_id: str
    mode: Mode
    state: JobState
    created_at: str
    url: str | None = None
    """Where the posting lives online, when the owner gave or pasted one."""
    started_at: str | None = None
    finished_at: str | None = None
    title: str | None = None
    company: str | None = None
    verdict: str | None = None
    gaps: tuple[str, ...] = ()
    """Ids of the unmet requirements, must-haves first."""
    matches: tuple[JobMatch, ...] = ()
    """Every requirement as judged, in posting order. Kept only when the
    posting does not fit: a CV's manifest already carries its role."""
    plan_key: str | None = None
    exported_version: int | None = None
    """The CV version the file in ``out/`` holds. Behind the live version
    after a revision, which is how the screen knows the export is stale."""
    exported_path: str | None = None
    error: str | None = None
    """The one-line reason a job failed."""
