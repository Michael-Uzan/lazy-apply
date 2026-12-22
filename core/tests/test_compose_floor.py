"""The floor: a CV shows at least two projects where the profile has them.

Projects here are fictional and parsed through the real ``parse_evidence``,
so a field the parser fills differently cannot pass every test by being
hand-typed.
"""

from typing import Any

from lazyapply_core.compose.floor import (
    FILL_RANK,
    apply_floor,
    is_fill_id,
    unplanned_projects,
)
from lazyapply_core.compose.history import HISTORY_RANK
from lazyapply_core.compose.keys import plan_key
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.compose.quota import PROJECT_BULLETS
from lazyapply_core.domain import Evidence, EvidenceKind
from lazyapply_core.ingest.parser import parse_evidence


def _project(name: str, *titles: str) -> tuple[Evidence, ...]:
    blocks = "\n\n".join(f"## {title}\ntags: [agents, rag]\n\nBuilt {title}." for title in titles)
    markdown = f"---\nkind: project\nname: {name}\nlinks:\n  Code: https://example.com/{name}\n---\n\n{blocks}\n"
    return parse_evidence(markdown, source_file=f"evidence/{name}.md")


def _plan(
    fit_fixtures_strong: dict[str, Any], *extra: Evidence
) -> tuple[Any, tuple[Evidence, ...]]:
    evidence = (*fit_fixtures_strong["evidence"], *extra)
    plan = build_plan(
        report=fit_fixtures_strong["report"],
        role=fit_fixtures_strong["role"],
        profile=fit_fixtures_strong["profile"],
        evidence=evidence,
    )
    return plan, evidence


def test_the_floor_promotes_the_best_ranked_until_two_projects(fit_fixtures_strong) -> None:
    """Catches a floor that takes candidates in file order instead of rank
    order: the project the model judged best would lose to the alphabet."""
    extra = (*_project("alpha", "One", "Two"), *_project("beta", "Three", "Four"))
    plan, evidence = _plan(fit_fixtures_strong, *extra)
    planned_projects = [p for p in plan.positions if p.kind is EvidenceKind.PROJECT]
    assert len(planned_projects) == 1  # lazy-apply, matched

    floored = apply_floor(
        plan,
        order=("beta", "alpha"),
        profile=fit_fixtures_strong["profile"],
        evidence=evidence,
    )

    ids = [p.position_id for p in floored.positions if p.kind is EvidenceKind.PROJECT]
    assert ids == ["lazy-apply", "beta"]


def test_a_planned_project_is_not_promoted_again(fit_fixtures_strong) -> None:
    """Catches candidates built from all evidence rather than the unplanned:
    the matched project would get a second heading with fill bullets."""
    plan, evidence = _plan(fit_fixtures_strong)

    assert "lazy-apply" not in {d.position_id for d in unplanned_projects(plan, evidence)}


def test_no_unplanned_projects_leaves_the_plan_unchanged(fit_fixtures_strong) -> None:
    """Catches a floor that assumes there is something to promote: a profile
    with no spare projects must pass through, not crash or invent one."""
    plan, evidence = _plan(fit_fixtures_strong)

    floored = apply_floor(plan, order=(), profile=fit_fixtures_strong["profile"], evidence=evidence)

    assert floored.positions == plan.positions


def test_promoted_entries_rank_below_matched_work_and_history(fit_fixtures_strong) -> None:
    """Catches a floor ranked 0 (it would outlast must-have bullets in the
    trim loop) or ranked above history, where a project nobody asked for
    costs the page a job's line, and then the hobbies, before it is itself
    trimmed. The link line still names it when every bullet goes."""
    extra = _project("alpha", "One", "Two", "Three")
    plan, evidence = _plan(fit_fixtures_strong, *extra)

    floored = apply_floor(
        plan, order=("alpha",), profile=fit_fixtures_strong["profile"], evidence=evidence
    )
    alpha = next(p for p in floored.positions if p.position_id == "alpha")

    assert FILL_RANK > HISTORY_RANK
    assert len(alpha.entries) == PROJECT_BULLETS
    assert all(entry.rank == FILL_RANK for entry in alpha.entries)
    assert all(is_fill_id(entry.requirement_id) for entry in alpha.entries)
    assert len({entry.requirement_id for entry in alpha.entries}) == PROJECT_BULLETS


def test_the_digest_shows_titles_and_tags_not_prose(fit_fixtures_strong) -> None:
    """Catches a digest built from ``composed_text`` or ``body``: the ranking
    call would be sent every project's prose."""
    plan, evidence = _plan(fit_fixtures_strong, *_project("alpha", "One"))

    digest = next(d for d in unplanned_projects(plan, evidence) if d.position_id == "alpha")

    assert digest.name == "alpha"
    assert digest.blocks == ("One [agents, rag]",)


def test_plan_key_follows_the_project_order(fit_fixtures_strong) -> None:
    """Catches a key that ignores the ranking: the room fill and the link line
    depend on it, so a stored CV would be reused for a different fill."""
    extra = (*_project("alpha", "One"), *_project("beta", "Two"))
    plan, evidence = _plan(fit_fixtures_strong, *extra)
    profile = fit_fixtures_strong["profile"]
    by_id = {ev.evidence_id: ev for ev in evidence}

    first = apply_floor(plan, order=("alpha", "beta"), profile=profile, evidence=evidence)
    again = apply_floor(plan, order=("alpha", "beta"), profile=profile, evidence=evidence)
    swapped = apply_floor(plan, order=("beta", "alpha"), profile=profile, evidence=evidence)

    def key(p: Any) -> str:
        return plan_key(p, by_id=by_id, model_id="m")

    assert key(first) == key(again)
    assert key(first) != key(swapped)
