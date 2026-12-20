"""The job state machine: exactly the spec's arrows, and nothing else."""

from __future__ import annotations

import pytest

from lazyapply_core.domain import Job, JobState, Mode
from lazyapply_core.jobs.states import TRANSITIONS, IllegalTransition, advance, annotate

SPEC_ARROWS = {
    (JobState.QUEUED, JobState.RUNNING),
    (JobState.RUNNING, JobState.DOESNT_FIT),
    (JobState.RUNNING, JobState.READY),
    (JobState.RUNNING, JobState.EXPORTED),
    (JobState.RUNNING, JobState.FAILED),
    (JobState.READY, JobState.EXPORTED),
    (JobState.EXPORTED, JobState.EXPORTED),
    # beyond the diagram, each named in the plan:
    (JobState.FAILED, JobState.QUEUED),
    (JobState.RUNNING, JobState.QUEUED),
    (JobState.READY, JobState.QUEUED),
    (JobState.EXPORTED, JobState.QUEUED),
    # tried again under thresholds changed on the settings screen:
    (JobState.DOESNT_FIT, JobState.QUEUED),
}


def _job(state: JobState) -> Job:
    return Job(
        job_id="2026-12-16-2053-abcd",
        profile_id="dana",
        mode=Mode.DEEP,
        state=state,
        created_at="2026-12-16T20:53:00",
    )


def test_every_spec_transition_is_allowed() -> None:
    """Catches a table that drifted from the spec's diagram in either
    direction: an arrow missing (a retry that cannot happen) or one added
    (a queued job that can be marked done without running)."""
    allowed = {(start, end) for start, ends in TRANSITIONS.items() for end in ends}

    assert allowed == SPEC_ARROWS


@pytest.mark.parametrize(("start", "end"), sorted(SPEC_ARROWS))
def test_each_arrow_advances(start: JobState, end: JobState) -> None:
    """Catches ``advance`` reading a different table from ``TRANSITIONS``."""
    assert advance(_job(start), end).state is end


def test_a_queued_job_cannot_jump_to_exported() -> None:
    """Catches ``advance`` as a plain setter: the dashboard would then show
    an exported job with no PDF behind it."""
    with pytest.raises(IllegalTransition, match="queued -> exported"):
        advance(_job(JobState.QUEUED), JobState.EXPORTED)


def test_advance_sets_the_given_fields() -> None:
    """Catches ``advance`` dropping the fields that travel with a state
    (a READY job without its plan key cannot be opened)."""
    job = advance(_job(JobState.RUNNING), JobState.READY, plan_key="315b85fe3b0edf16")

    assert job.plan_key == "315b85fe3b0edf16"
    assert job.state is JobState.READY


def test_annotate_changes_fields_but_never_the_state() -> None:
    """Catches a side door round the table: naming a running job must not
    be able to move it, or a job could reach any state with no arrow."""
    running = _job(JobState.RUNNING)

    named = annotate(running, title="Backend Engineer", company="Acme")

    assert (named.state, named.title, named.company) == (
        JobState.RUNNING,
        "Backend Engineer",
        "Acme",
    )
    with pytest.raises(IllegalTransition):
        annotate(running, state=JobState.READY)
