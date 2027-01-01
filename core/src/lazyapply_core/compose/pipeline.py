"""The gate, and one call that runs the graph.

Two jobs, both of them the caller's business rather than the graph's:

- **The gate.** A CV is produced only on GENERATE. BORDERLINE and SKIP return
  the gap list, which ``fit`` already prints. Refusing here rather than inside
  the graph keeps every node's state non-optional, and means a posting the
  system has already said no to never costs a token.
- **Reuse.** A CV whose ``plan_key`` is already in the store is returned
  byte for byte, before the run is priced. Here rather than in a graph node
  because the estimate is computed before ``invoke``, so no node could get in
  front of it -- and pricing, then gating, a run that is about to make zero
  calls is how ``--max-spend`` ends up refusing a free CV.
- **Turning leftover violations into a failure.** Both cycles return what they
  could not fix rather than raising, so that the caller can report it. This is
  that caller, and it tells the two failures apart by *where the graph
  stopped*: ``give_up`` ends at ``verify`` with no render, the render loop
  always renders something. A state with violations and no PDF is ungrounded
  content; one with both is a layout the trim loop could not fix.
"""

from __future__ import annotations

from dataclasses import dataclass

from lazyapply_core.compose.base import Composer, CompositionError
from lazyapply_core.compose.cache import BulletCache, ProjectRankCache, TitleCache
from lazyapply_core.compose.cutoff import apply_cutoff
from lazyapply_core.compose.estimate import CostEstimate, estimate_cv_cost
from lazyapply_core.compose.experience import opening_for
from lazyapply_core.compose.floor import apply_floor, unplanned_projects
from lazyapply_core.compose.graph import build_graph
from lazyapply_core.compose.keys import plan_key as compute_plan_key
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.compose.quota import apply_quota
from lazyapply_core.compose.rank import rank_projects
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.compose.store import CvStore, StoredCv
from lazyapply_core.config import SHIPPED_LIMITS, CvLimits
from lazyapply_core.domain import (
    Evidence,
    FitReport,
    Profile,
    Progress,
    Role,
    SelectionPlan,
    Stage,
    Verdict,
    no_progress,
)
from lazyapply_core.telemetry import Run


@dataclass(frozen=True)
class ComposeResult:
    """A finished CV, with everything needed to explain and to store it."""

    rendered: RenderedCv
    plan: SelectionPlan
    trims: int
    repairs: int

    plan_key: str
    """Identifies this CV in the store. Printed by ``lazyapply plan`` and the
    only thing a reuse hit is decided on."""

    reused: bool
    """True when the PDF came from the store rather than from a model.

    The distinction is worth a field because it is the one thing a user
    cannot see from the output: a reused CV is byte-identical by design.
    """

    bullets: dict[str, PositionBullets] | None
    """``None`` on a reused CV.

    Not an empty dict: the prose was never recomputed and the store
    deliberately keeps no copy of it, so there is nothing truthful to put
    here. Optional rather than absent so that mypy makes every caller say
    which case it is handling.
    """

    summary: str | None
    """``None`` on a reused CV, for the same reason as ``bullets``."""

    estimate: CostEstimate
    """What the run was priced at before it started. Reported so the first
    run's cost is visible, which is the only way slice 8's "the second run is
    free" can be shown rather than asserted -- and zero on a reused run,
    which is the truth rather than a stale cold price."""


def plan_for(
    *,
    report: FitReport,
    role: Role,
    profile: Profile,
    evidence: dict[str, Evidence],
    now: str,
    limits: CvLimits,
    opening: str = "",
) -> SelectionPlan:
    """The plan a run composes against: grouped by position, cut to recent
    jobs, then cut to the page.

    ``now`` is ``YYYY-MM``, passed in because the cutoff never reads the clock.
    ``limits`` has no default, here and in ``with_projects``: a caller that
    forgot it would compute another key than ``compose_cv`` does.

    Guarantees one answer to "what will this CV be asked to say": the gate, the
    cache keys and the graph all read this object, so a caller that wants the
    keys (the CV evals) gets the same ones ``compose_cv`` will use.

    Raises:
        ValueError: from ``build_plan``, when employment evidence names an
            employer that is not in ``profile.json``.
    """
    planned = build_plan(
        report=report,
        role=role,
        profile=profile,
        evidence=tuple(evidence.values()),
        opening=opening,
    )
    recent = apply_cutoff(
        planned,
        profile=profile,
        role=role,
        now=now,
        max_positions=limits.max_positions,
        max_years_back=limits.max_years_back,
    )

    return recent.model_copy(update={"positions": apply_quota(recent.positions)})


def with_projects(
    plan: SelectionPlan,
    *,
    role: Role,
    profile: Profile,
    evidence: dict[str, Evidence],
    composer: Composer,
    limits: CvLimits,
    ranks: ProjectRankCache | None = None,
) -> SelectionPlan:
    """``plan`` with the profile's projects ranked for ``role`` and the floor applied.

    Separate from ``plan_for`` because ranking is a model call and ``plan_for``
    is pure. Every caller that wants the key a run will use calls both, in this
    order, exactly as ``opening_for`` sits beside it.
    """
    everything = tuple(evidence.values())
    order = rank_projects(
        role, unplanned_projects(plan, everything), composer=composer, cache=ranks
    )

    return apply_floor(
        plan, order=order, profile=profile, evidence=everything, minimum=limits.min_projects
    )


def compose_cv(
    *,
    report: FitReport,
    role: Role,
    profile: Profile,
    evidence: dict[str, Evidence],
    composer: Composer,
    now: str,
    limits: CvLimits = SHIPPED_LIMITS,
    max_spend: float | None = None,
    cache: BulletCache | None = None,
    store: CvStore | None = None,
    titles: TitleCache | None = None,
    ranks: ProjectRankCache | None = None,
    run: Run | None = None,
    progress: Progress = no_progress,
) -> ComposeResult:
    """Run the composer graph over a GENERATE verdict.

    Args:
        now: the current month, ``YYYY-MM``, for the position cutoff.
        limits: how many jobs and projects, and how far back.
        max_spend: refuse to start if the worst case exceeds this, in USD.
            ``None`` disables the gate, which is the default: the number is
            still computed and reported either way.
        cache: composed bullets to reuse and to add to. ``None`` composes
            every position from scratch and stores nothing.
        store: finished CVs to reuse and to add to. ``None`` composes every
            time and stores nothing.
        titles: earlier title picks to reuse and to add to.
        ranks: earlier project rankings to reuse and to add to.
        run: where to log the calls the two caches avoid. ``None`` logs none.
        progress: told each stage as it starts. A reused CV reports only
            planning, because nothing is written.

    Raises:
        CompositionError: if the verdict is not GENERATE, if the run would
            cost more than ``max_spend`` or has no known price to hold to
            it, if a bullet cannot be placed, if
            content verification could not be satisfied within the repair
            bound, or if the page could not be made to fit.
    """
    if report.verdict is not Verdict.GENERATE:
        raise CompositionError(
            f"the verdict is {report.verdict.value}, so there is no CV to write -- "
            f"run `lazyapply fit` to see which must-haves are unmet"
        )

    progress(Stage.PLANNING)
    # Planned here rather than left to the graph's ``select`` node, because
    # pricing the run needs the plan and refusing it has to happen before the
    # first call. ``select`` skips a plan already in state, so this is built
    # once and the graph composes against the very object that was gated.
    opening = opening_for(role, profile, composer=composer, cache=titles)
    plan = with_projects(
        plan_for(
            report=report,
            role=role,
            profile=profile,
            evidence=evidence,
            now=now,
            limits=limits,
            opening=opening,
        ),
        role=role,
        profile=profile,
        evidence=evidence,
        composer=composer,
        limits=limits,
        ranks=ranks,
    )
    key = compute_plan_key(plan, by_id=evidence, model_id=composer.model_id)

    stored = store.get(key) if store is not None else None
    if stored is not None:
        if run is not None and stored.manifest.input_tokens:
            run.record_hit(
                composer.model_id,
                input_tokens=stored.manifest.input_tokens,
                output_tokens=stored.manifest.output_tokens,
            )
        return _reused(stored, plan=plan, plan_key=key)

    estimate = estimate_cv_cost(
        plan,
        evidence=evidence,
        role=role,
        profile=profile,
        model=composer.model_id,
        cache=cache,
    )
    worst_case = estimate.worst_case_usd
    if max_spend is not None and worst_case is None:
        raise CompositionError(
            f"no known price for {composer.model_id}, so --max-spend cannot be checked"
        )
    if max_spend is not None and worst_case is not None and worst_case > max_spend:
        raise CompositionError(
            f"this CV would cost up to ${worst_case:.4f} "
            f"({estimate.calls} calls), over the --max-spend of ${max_spend:.4f}"
        )

    final = build_graph(composer, progress).invoke(
        {
            "report": report,
            "role": role,
            "profile": profile,
            "evidence": evidence,
            "plan": plan,
            "now": now,
            "cache": cache,
            "store": store,
            "model_id": composer.model_id,
            "plan_key": key,
            "run": run,
        }
    )

    violations = final.get("violations") or ()
    if violations:
        detail = "; ".join(violation.detail for violation in violations)
        if final.get("rendered") is None:
            raise CompositionError(f"the CV could not be grounded: {detail}")
        raise CompositionError(f"the CV could not be laid out: {detail}")

    return ComposeResult(
        rendered=final["rendered"],
        plan=final["plan"],
        bullets=final["bullets"],
        summary=final["summary"],
        trims=final.get("trims", 0),
        repairs=final.get("repairs", 0),
        plan_key=key,
        reused=False,
        estimate=estimate,
    )


def _reused(stored: StoredCv, *, plan: SelectionPlan, plan_key: str) -> ComposeResult:
    """A result built from the store, with no model and no renderer.

    ``page_count=1`` is an assumption and a safe one: a CV only reaches the
    store after ``coverage``, which only runs once ``verify_layout`` found no
    PAGE_COUNT violation. The alternative -- reopening the PDF to count its
    pages -- would pull WeasyPrint onto the one path that needs no renderer
    at all.

    ``boxes`` and ``links`` are empty for the same reason. They exist to feed
    the layout checks, and those have already passed for these exact bytes.
    """
    return ComposeResult(
        rendered=RenderedCv(pdf=stored.pdf, page_count=1, boxes=()),
        plan=plan,
        bullets=None,
        summary=None,
        trims=0,
        repairs=0,
        plan_key=plan_key,
        reused=True,
        estimate=CostEstimate(calls=0, input_tokens=0, output_tokens=0, worst_case_usd=0.0),
    )
