"""Shared fixtures. Everything here is offline: no API key, no Qdrant."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from lazyapply_core.compose.plan import build_plan
from lazyapply_core.config import REPO_ROOT, Thresholds
from lazyapply_core.domain import (
    Evidence,
    EvidencePack,
    MatchStatus,
    Position,
    Profile,
    Requirement,
    RequirementCategory,
    RequirementEvidence,
    RequirementKind,
    Role,
    ScoredEvidence,
)
from lazyapply_core.evaluate.engine import evaluate_fit
from lazyapply_core.evaluate.fake import FakeEvaluator
from lazyapply_core.evaluate.schema import JudgedRequirement, Judgment
from lazyapply_core.ingest.parser import parse_evidence
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.ingest.profile import profile_version as _profile_version
from lazyapply_core.tui import folder_picker

EXAMPLE_DIR = REPO_ROOT / "data/example"
EXAMPLE_CACHE = EXAMPLE_DIR / "cache/roles"

NOW = "2026-12"
"""The month tests treat as today, so no test depends on the clock."""


@pytest.fixture(autouse=True)
def _own_home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A home that does not exist yet, so no test can reach the real one."""
    home = tmp_path_factory.mktemp("home") / "LazyApply"
    monkeypatch.setenv("LAZYAPPLY_HOME", str(home))
    monkeypatch.delenv("QDRANT_URL", raising=False)

    return home


@pytest.fixture(autouse=True)
def _no_folder_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test may open a real Finder window; one that wants it brings a stand-in."""
    monkeypatch.setattr(folder_picker, "available", lambda: False)


@pytest.fixture
def seeded_cache(tmp_path: Path) -> Path:
    """A cache directory holding the committed real extractions.

    ``--fake`` swaps in a canned extractor whose requirement ids differ from
    the real ones, and ``core/evals/golden.yaml`` labels the real ids. Seeding
    the cache lets a test run the eval path offline against the ids the labels
    actually refer to.
    """
    shutil.copytree(EXAMPLE_CACHE, tmp_path / "roles")
    return tmp_path


@pytest.fixture
def evidence() -> Evidence:
    return Evidence(
        evidence_id="ev_northwind__real-time-trading-dashboard",
        title="Real-time trading dashboard",
        body="Rebuilt the trading dashboard as a React + TypeScript application.",
        composed_text=(
            "Northwind Trading — Real-time trading dashboard\n"
            "tags: react, typescript\n"
            "Rebuilt the trading dashboard as a React + TypeScript application."
        ),
        content_hash="0123456789abcdef",
        company="Northwind Trading",
        role="Senior Full-Stack Engineer",
        start="2022-03",
        end="present",
        tags=("react", "typescript"),
        source_file="evidence/northwind.md",
    )


def _cached_role(cache_file: str, raw_file: str) -> Role:
    """A Role built from a committed extraction, rather than a hand-typed one.

    Hand-typing requirement ids would silently drift from the ones the
    golden eval and the cache actually use -- this reads the same file both
    reference.
    """
    cached: dict[str, Any] = json.loads((EXAMPLE_CACHE / cache_file).read_text())
    requirements = tuple(
        Requirement(
            id=r["id"],
            text=r["text"],
            kind=RequirementKind(r["kind"]),
            category=RequirementCategory(r["category"]),
        )
        for r in cached["requirements"]
    )
    return Role(
        role_id=cache_file.removesuffix(".json"),
        title=cached["title"],
        company=cached["company"],
        raw_text=(EXAMPLE_DIR / "roles" / raw_file).read_text(),
        requirements=requirements,
    )


def _all_evidence() -> tuple[Evidence, ...]:
    """Every block from the example profile's hand-authored evidence files,
    parsed the same way ingest parses them -- so a fixture id typo fails as
    an unknown-citation error, not as a silently different story."""
    evidence_dir = EXAMPLE_DIR / "evidence"
    return tuple(
        ev
        for md_file in sorted(evidence_dir.glob("*.md"))
        for ev in parse_evidence(md_file.read_text(), source_file=f"evidence/{md_file.name}")
    )


def _by_title(evidence: tuple[Evidence, ...], title: str) -> Evidence:
    return next(ev for ev in evidence if ev.title == title)


def _report_for(role: Role, profile: Profile, hits: dict[str, tuple[Evidence, ...]]) -> Any:
    """Run the real evaluate_fit pipeline with a FakeEvaluator, so the report
    is grounded by the same citation verifier the real model's output goes
    through -- not merely assembled by hand."""
    pack = EvidencePack(
        role_id=role.role_id,
        items=tuple(
            RequirementEvidence(
                requirement=req,
                hits=tuple(ScoredEvidence(evidence=ev, score=0.8) for ev in hits.get(req.id, ())),
            )
            for req in role.requirements
        ),
    )
    judgment = Judgment(
        matches=[
            JudgedRequirement(
                requirement_id=req.id,
                status=MatchStatus.STRONG if hits.get(req.id) else MatchStatus.NONE,
                evidence_ids=[ev.evidence_id for ev in hits.get(req.id, ())],
                rationale=f"evidence for {req.id}" if hits.get(req.id) else "no match",
            )
            for req in role.requirements
        ]
    )
    return evaluate_fit(
        role,
        pack,
        profile,
        evaluator=FakeEvaluator(judgment),
        thresholds=Thresholds(),
        profile_version=_profile_version(profile),
    )


@pytest.fixture
def fit_fixtures_strong() -> dict[str, Any]:
    """A rich match: the fintech posting against the example profile.

    ``architecture_ownership`` is deliberately answered by evidence from two
    different positions (an employer and a project), so the grouping and
    links tests have a plan with more than one position to tell apart --
    a one-entry, one-position plan would pass under several wrong groupings.
    """
    profile = load_profile(EXAMPLE_DIR / "profile.json")
    evidence = _all_evidence()
    role = _cached_role("207aace0a6157aff.json", "strong-match.txt")

    trading_dashboard = _by_title(evidence, "Real-time trading dashboard")
    graphql_federation = _by_title(evidence, "GraphQL federation across four services")
    event_driven_pipeline = _by_title(evidence, "Event-driven order pipeline")
    clinical_etl = _by_title(evidence, "Python ETL for clinical data")
    mentoring = _by_title(evidence, "Mentoring and code review culture")
    grounded_rag = _by_title(evidence, "Grounded RAG fit engine")

    hits = {
        "react_production": (trading_dashboard,),
        "typescript": (trading_dashboard,),
        "api_design": (graphql_federation,),
        "nodejs_services": (graphql_federation,),
        "postgres_data_modelling": (clinical_etl,),
        "realtime_browser": (trading_dashboard,),
        "performance_work": (trading_dashboard,),
        "architecture_ownership": (graphql_federation, grounded_rag),
        "fintech_domain": (trading_dashboard,),
        "event_driven": (event_driven_pipeline,),
        "mentoring_tech_lead": (mentoring,),
    }

    report = _report_for(role, profile, hits)
    return {"report": report, "role": role, "profile": profile, "evidence": evidence}


@pytest.fixture
def fit_fixtures_weak() -> dict[str, Any]:
    """A barely-matching posting: embedded firmware against a full-stack
    profile. Every requirement -- ``medical_regulatory`` included -- scores
    NONE, which is exactly what the exclusion test needs: an id that is
    present in the role and genuinely unanswered, not merely absent."""
    profile = load_profile(EXAMPLE_DIR / "profile.json")
    evidence = _all_evidence()
    role = _cached_role("57da82c49b1ec0a6.json", "bad-match.txt")

    report = _report_for(role, profile, hits={})
    return {"report": report, "role": role, "profile": profile, "evidence": evidence}


@pytest.fixture
def plan_fixtures(fit_fixtures_strong: dict[str, Any]) -> dict[str, Any]:
    """A real ``SelectionPlan`` built from the strong fit, plus everything
    the key functions need so a test doesn't re-derive it by hand.

    ``reworded_by_id`` changes the ``content_hash`` of a block the first
    position actually cites; ``unrelated_reworded_by_id`` changes the
    ``content_hash`` of a block it does not. The two are different fixtures,
    not one, because a key that is sensitive to the first and insensitive to
    the second is the whole point of ``position_key`` -- a fixture where
    every piece of evidence is equally "related" could not tell the two
    apart.
    """
    plan = build_plan(
        report=fit_fixtures_strong["report"],
        role=fit_fixtures_strong["role"],
        profile=fit_fixtures_strong["profile"],
        evidence=fit_fixtures_strong["evidence"],
    )
    position = plan.positions[0]
    by_id = {ev.evidence_id: ev for ev in fit_fixtures_strong["evidence"]}

    cited_ids = {eid for entry in position.entries for eid in entry.evidence_ids}
    cited = next(iter(cited_ids))
    unrelated = next(eid for eid in by_id if eid not in cited_ids)

    reworded_by_id = {
        **by_id,
        cited: by_id[cited].model_copy(update={"content_hash": "ffffffffffffffff"}),
    }
    unrelated_reworded_by_id = {
        **by_id,
        unrelated: by_id[unrelated].model_copy(update={"content_hash": "ffffffffffffffff"}),
    }

    key_args = {"by_id": by_id, "model_id": "claude-haiku-4-5", "prompts": "test-prompts"}
    plan_key_args = {**key_args, "template_version": 1}

    return {
        "plan": plan,
        "position": position,
        "by_id": by_id,
        "reworded_by_id": reworded_by_id,
        "unrelated_reworded_by_id": unrelated_reworded_by_id,
        "key_args": key_args,
        "plan_key_args": plan_key_args,
    }


@pytest.fixture
def content_fixtures(
    fit_fixtures_strong: dict[str, Any], plan_fixtures: dict[str, Any]
) -> dict[str, Any]:
    """A real ``CvContent``, composed offline from the real plan.

    Built through ``FakeComposer`` and ``build_content`` rather than typed by
    hand, so the ranks, budgets and headings in it are the ones the shipped
    bridge produces. A hand-typed CvContent would let a bridge bug pass every
    verifier test downstream.

    Takes both upstream fixtures rather than threading a ``report`` key
    through ``plan_fixtures``: pytest caches a fixture per test, so the report
    here is the same object the plan was built from, and ``plan_fixtures``
    keeps answering only the question it was written for.
    """
    from lazyapply_core.compose.content import build_content
    from lazyapply_core.compose.fake import FakeComposer

    plan = plan_fixtures["plan"]
    by_id = plan_fixtures["by_id"]
    profile = fit_fixtures_strong["profile"]
    role = fit_fixtures_strong["role"]

    composer = FakeComposer()
    bullets = {
        position.position_id: composer.write_position(
            position, evidence=by_id, profile=profile, role=role
        )
        for position in plan.positions
    }
    summary = composer.write_summary(
        tuple(bullet for written in bullets.values() for bullet in written.bullets),
        role=role,
        profile=profile,
    )

    return {
        "content": build_content(plan, bullets=bullets, summary=summary.text),
        "bullets": bullets,
        "plan": plan,
        "by_id": by_id,
        "profile": profile,
        "role": role,
        "report": fit_fixtures_strong["report"],
    }


def with_jobs(fixtures: dict[str, Any], jobs: list[tuple[str, str, str]]) -> dict[str, Any]:
    """``fixtures`` with extra jobs added, through real code.

    Each ``(company, start, end)`` becomes a profile position and one parsed
    evidence block, so ``build_plan`` gives every job a history entry the way
    it would for a real candidate.
    """
    profile = fixtures["profile"]
    evidence = list(fixtures["evidence"])
    positions = list(profile.positions)
    for company, start, end in jobs:
        text = (
            f"---\ncompany: {company}\nrole: Engineer\nstart: {start}\nend: {end}\n---\n\n"
            f"## Work at {company}\ntags: [python]\n\nBuilt things at {company}.\n"
        )
        slug = company.lower().replace(" ", "-")
        evidence.extend(parse_evidence(text, source_file=f"evidence/{slug}.md"))
        positions.append(Position(company=company, title="Engineer", start=start, end=end))

    return {
        **fixtures,
        "profile": profile.model_copy(update={"positions": tuple(positions)}),
        "evidence": tuple(evidence),
    }


@pytest.fixture
def career(fit_fixtures_weak: dict[str, Any]) -> Any:
    """Builds the weak-match fixtures with extra jobs added."""

    def make(jobs: list[tuple[str, str, str]]) -> dict[str, Any]:
        return with_jobs(fit_fixtures_weak, jobs)

    return make
