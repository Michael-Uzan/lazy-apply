"""Running one job: fit, then a CV when it fits, then export in quick mode."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from lazyapply_core.config import load_settings
from lazyapply_core.domain import (
    Evidence,
    Job,
    JobState,
    Mode,
    Move,
    Profile,
    Revision,
    Stage,
    Target,
    TargetKind,
)
from lazyapply_core.evaluate import EvaluationError
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.jobs.run import ModelGone, UsageLimitReached, export_job, run_job
from lazyapply_core.jobs.states import advance
from lazyapply_core.jobs.store import JobStore
from lazyapply_core.llm.base import ModelUnavailable, UsageLimitError
from lazyapply_core.service import Deps, build_deps, revise_cv
from lazyapply_core.service.stored import current_cv
from lazyapply_core.telemetry import Run
from service_fixtures import EXAMPLE

NOW = datetime(2026, 12, 16, 20, 53)


@dataclasses.dataclass
class World:
    profile: Profile
    evidence: dict[str, Evidence]
    deps: Deps
    jobs: JobStore
    out: Path

    def run(
        self,
        role: str,
        mode: Mode = Mode.DEEP,
        *,
        url: str | None = None,
        named: Callable[[Job], None] | None = None,
        progress: Callable[[Stage], None] | None = None,
        mode_now: Callable[[], Mode] | None = None,
    ) -> Job:
        posting = (EXAMPLE / "roles" / role).read_text()
        job = self.jobs.add(
            posting, profile_id=self.profile.profile_id, mode=mode, now=NOW, url=url
        )
        hooks: dict[str, Any] = {}
        if named is not None:
            hooks["named"] = named
        if progress is not None:
            hooks["progress"] = progress
        if mode_now is not None:
            hooks["mode_now"] = mode_now

        return run_job(
            advance(job, JobState.RUNNING),
            posting,
            profile=self.profile,
            evidence=self.evidence,
            deps=self.deps,
            top_k=5,
            out_dir=self.out,
            now=NOW,
            **hooks,
        )


class Raising:
    """An evaluator that fails the way a real one wraps a CLI failure."""

    def __init__(self, error: Exception) -> None:
        self._error = error

    def judge(self, *args: object, **kwargs: object) -> object:
        raise self._error


@pytest.fixture
def world(seeded_cache: Path, tmp_path: Path) -> World:
    settings = load_settings(EXAMPLE, seeded_cache)
    deps = build_deps(settings, fake=True, run=Run.off())
    evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}

    return World(
        profile=load_profile(settings.profile_path),
        evidence=evidence,
        deps=deps,
        jobs=JobStore(tmp_path / "jobs"),
        out=tmp_path / "out",
    )


def test_a_fitting_posting_in_deep_mode_is_ready_and_writes_nothing_to_out(
    world: World,
) -> None:
    """Catches deep mode exporting on its own: the spec's anti-goal is any
    file under ``out/`` before the owner has reviewed the CV."""
    job = world.run("strong-match.txt")

    assert job.state is JobState.READY
    assert job.plan_key
    assert job.title
    assert not world.out.exists()


def test_a_fitting_posting_in_quick_mode_is_exported(world: World) -> None:
    """Catches quick mode stopping at READY, or recording an export whose
    file is not the live version's PDF."""
    job = world.run("strong-match.txt", Mode.QUICK)

    assert job.state is JobState.EXPORTED
    assert job.exported_path is not None
    assert job.plan_key is not None
    live = current_cv(job.plan_key, deps=world.deps, profile_id="dana-levi")
    assert Path(job.exported_path).read_bytes() == live.pdf
    assert job.exported_version == live.version


def test_only_a_posting_that_does_not_fit_keeps_its_matches(world: World) -> None:
    """Catches matches dropped on a skip, which the fit screen could then only
    get by judging again, or kept on a CV, whose manifest already has the role."""
    skipped, fits = world.run("bad-match.txt"), world.run("strong-match.txt")

    assert {m.requirement.id for m in skipped.matches} >= set(skipped.gaps)
    assert all(m.requirement.id == m.match.requirement_id for m in skipped.matches)
    assert fits.matches == ()


def test_a_posting_that_does_not_fit_keeps_its_gaps(world: World) -> None:
    """Catches a skip recorded without its gaps or its title: the dashboard
    shows "doesn't fit · 3 gaps" and the fit screen lists them, from the job
    alone if the cache is gone."""
    job = world.run("bad-match.txt")

    assert job.state is JobState.DOESNT_FIT
    assert job.gaps
    assert job.verdict in {"skip", "borderline"}
    assert job.title
    assert job.plan_key is None


def test_a_usage_limit_deep_in_the_chain_is_raised_not_failed(world: World) -> None:
    """Catches a check of the outermost exception only: the evaluator wraps
    the CLI's ``UsageLimitError`` in ``EvaluationError``, so the limit would
    be recorded as an ordinary failure and every waiting job would follow."""
    try:
        raise UsageLimitError("claude: usage limit reached")
    except UsageLimitError as cause:
        wrapped = EvaluationError("the judge could not answer")
        wrapped.__cause__ = cause
    world.deps = dataclasses.replace(world.deps, evaluator=Raising(wrapped))

    with pytest.raises(UsageLimitReached, match="usage limit reached"):
        world.run("strong-match.txt")


def test_a_missing_model_is_not_a_failed_posting(world: World) -> None:
    """Catches a retired model recorded as this posting's failure: the next one would fail the
    same way, and each would need its own ``r`` after the model is changed."""
    said = "Claude does not offer claude-opus-9 to you: choose another"
    try:
        raise ModelUnavailable(said)
    except ModelUnavailable as cause:
        wrapped = EvaluationError(said)
        wrapped.__cause__ = cause
    world.deps = dataclasses.replace(world.deps, evaluator=Raising(wrapped))

    with pytest.raises(ModelGone) as stopped:
        world.run("strong-match.txt")

    assert str(stopped.value) == said


def test_any_other_failure_fails_only_this_job(world: World) -> None:
    """Catches an unexpected exception escaping ``run_job`` (the worker would
    die and the queue stop) or being recorded without its type, which is the
    only clue to a bug."""
    world.deps = dataclasses.replace(world.deps, evaluator=Raising(RuntimeError("boom")))

    job = world.run("strong-match.txt")

    assert job.state is JobState.FAILED
    assert job.error == "RuntimeError: boom"


def test_a_user_error_is_recorded_as_its_own_sentence(world: World) -> None:
    """Catches every failure prefixed with its type: a user error's message
    already says what to do, and is shown as written."""
    error = EvaluationError("the judge cited evidence it was not given")
    world.deps = dataclasses.replace(world.deps, evaluator=Raising(error))

    job = world.run("strong-match.txt")

    assert job.error == "the judge cited evidence it was not given"


def test_export_after_a_revision_exports_the_live_version(world: World) -> None:
    """Catches an export of the version the job was generated at: after a
    revision the owner exports what is on screen, not the first draft."""
    ready = world.run("strong-match.txt")
    assert ready.plan_key is not None
    first = current_cv(ready.plan_key, deps=world.deps, profile_id="dana-levi")
    bullet = first.content.experience[0].bullets[0]
    position = world.evidence[bullet.evidence_ids[0]].position_id
    target = Target(kind=TargetKind.BULLET, position_id=position, index=0)
    revise_cv(
        ready.plan_key,
        Revision(target=target, move=Move.SHORTER),
        profile=world.profile,
        evidence=world.evidence,
        deps=world.deps,
    )

    exported = export_job(ready, profile=world.profile, deps=world.deps, out_dir=world.out)

    live = current_cv(ready.plan_key, deps=world.deps, profile_id="dana-levi")
    assert exported.exported_version == live.version == 2
    assert exported.exported_path is not None
    assert Path(exported.exported_path).read_bytes() == live.pdf


def test_the_role_is_named_before_the_cv_is_written(world: World) -> None:
    """Catches title and company reaching the job only when it finishes: the
    dashboard would say "reading the posting" through a minute of writing."""
    seen: list[Stage] = []
    named: list[tuple[Job, list[Stage]]] = []

    world.run(
        "strong-match.txt",
        named=lambda job: named.append((job, list(seen))),
        progress=seen.append,
    )

    ((job, stages_so_far),) = named
    assert job.state is JobState.RUNNING
    assert job.title and job.company
    assert Stage.JUDGING in stages_so_far
    assert Stage.PLANNING not in stages_so_far


def test_a_quick_export_records_the_postings_link(world: World) -> None:
    """Catches the link kept in ``job.json`` but never handed to the export,
    so ``role.json`` in ``out/`` has no way back to the post."""
    link = "https://www.linkedin.com/jobs/view/4012345678/"

    job = world.run("strong-match.txt", Mode.QUICK, url=link)

    assert job.exported_path is not None
    record = json.loads((Path(job.exported_path).parent / "role.json").read_text())
    assert record["url"] == link


def test_the_mode_is_read_when_the_cv_is_done(world: World) -> None:
    """Catches the export decided by the mode the job started with: the
    owner may switch a running posting to quick, and the switch must count."""
    job = world.run("strong-match.txt", Mode.DEEP, mode_now=lambda: Mode.QUICK)

    assert (job.state, job.mode) == (JobState.EXPORTED, Mode.QUICK)


def test_a_quick_posting_stops_before_a_model_call_when_nothing_can_be_written(
    world: World,
) -> None:
    """Catches a CV paid for and then dropped: the drive is unplugged, and
    quick mode would only find out at the export."""
    world.out.touch()  # a file where the folder goes
    world.deps = dataclasses.replace(
        world.deps, evaluator=Raising(AssertionError("a model was asked"))
    )

    job = world.run("strong-match.txt", Mode.QUICK)

    assert job.state is JobState.FAILED
    assert job.error is not None
    assert job.error.startswith("cannot write to")


def test_a_deep_posting_does_not_need_the_folder_until_it_is_exported(world: World) -> None:
    """Catches review blocked by a missing drive, and an export that fails
    with a bare ``errno`` instead of the folder's name."""
    world.out.touch()

    job = world.run("strong-match.txt")

    assert job.state is JobState.READY
    with pytest.raises(ValueError, match="cannot write to"):
        export_job(job, profile=world.profile, deps=world.deps, out_dir=world.out)
