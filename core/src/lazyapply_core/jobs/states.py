"""Which job state may follow which, as one table.

The spec draws the diagram; this is it, plus the five arrows back to
``queued`` that the diagram implies: retry after a failure, a job found
``running`` at start-up (the process died mid-job) or paused by the usage
limit, retry of a ``ready`` or ``exported`` job whose stored CV was deleted
from ``.cache/``, and another try at a posting that did not fit.
``exported -> exported`` is a re-export after a revision.

A table rather than ``if`` chains so the test can compare it with the spec's
arrows as a set, in both directions.
"""

from __future__ import annotations

from typing import Any

from lazyapply_core.domain import Job, JobState

_S = JobState

TRANSITIONS: dict[JobState, frozenset[JobState]] = {
    _S.QUEUED: frozenset({_S.RUNNING}),
    _S.RUNNING: frozenset({_S.DOESNT_FIT, _S.READY, _S.EXPORTED, _S.FAILED, _S.QUEUED}),
    _S.READY: frozenset({_S.EXPORTED, _S.QUEUED}),
    _S.EXPORTED: frozenset({_S.EXPORTED, _S.QUEUED}),
    _S.FAILED: frozenset({_S.QUEUED}),
    _S.DOESNT_FIT: frozenset({_S.QUEUED}),
}
"""State -> the states it may move to.

``doesnt_fit`` was final once: the judgments come back from the cache, so
running it again said the same thing. That held while the thresholds could not
change. Now the settings screen can lower them, and the same judgments may
then give a CV, so it can go back in the queue like a failure can."""


class IllegalTransition(ValueError):
    """A move the table does not allow, or a change to a running job."""


def advance(job: Job, to: JobState, **changes: Any) -> Job:
    """``job`` in state ``to``, with ``changes`` applied.

    Raises:
        IllegalTransition: ``TRANSITIONS`` has no arrow from ``job.state`` to ``to``.
    """
    if to not in TRANSITIONS[job.state]:
        raise IllegalTransition(f"a job cannot go {job.state.value} -> {to.value}")
    moved = job.model_copy(update={**changes, "state": to})

    return moved


def annotate(job: Job, **changes: Any) -> Job:
    """``job`` with ``changes`` applied and its state unchanged.

    For what is learnt mid-state, like a running job's title once the posting
    is read. Kept apart from ``advance`` so the table stays the only way to
    move a job, and the table keeps no ``running -> running`` arrow the spec
    does not draw.

    Raises:
        IllegalTransition: ``changes`` tries to set the state.
    """
    if "state" in changes:
        raise IllegalTransition("annotate never moves a job; use advance")
    noted = job.model_copy(update=changes)

    return noted
