"""CV evaluation: four assertions and two reported numbers.

Phase 1's evals score a model against labels. Most of what can go wrong with a
CV is not a model failing a label but the *pipeline* failing a guarantee, so
most of these metrics are assertions: a non-zero ``fact_violations`` is a bug,
not a number to improve. Everything runs through whatever ``Composer`` it is
handed -- the fake by default -- so the suite measures code, and the one thing
that needs the real model (prose quality) is deliberately not measured here.

The fact count is computed here, by running the verifiers again, rather than
read off ``compose_cv``. The pipeline raises when a violation survives repair,
so a count taken from its result could only ever be zero -- a metric that
cannot fail measures nothing. Re-running them also keeps the warm run honest:
a reused CV carries no bullets, so the check reads them back from the bullet
cache, which only ever holds bullets from a page that passed.

"Covered" counts requirements, not bullets: a page that answers one
requirement eight times would otherwise read as full coverage. A requirement is
represented when a bullet on the page cites a block the *report* chose for it,
not only when a bullet is addressed to it. The first version counted the latter
and measured 4 of 8 on the example: the page quota drops entries by rank to fit
one page, and one bullet citing the dashboard block answers React, TypeScript
and real-time browser work at once. Asking "did the page lose the evidence the
verdict rests on" is the question the label means; asking "does each requirement
own a line" is a different one the quota exists to answer no. It is read from
the bullets after the quota, before the trim loop; ``compose_cv`` re-verifies
coverage after trimming and raises, so a trimmed-away block fails the run
rather than this count. ``addressed``, the stricter count of requirements that
own a bullet, is reported beside it without being asserted.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.cache import BulletCache, TitleCache
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.keys import position_key
from lazyapply_core.compose.pipeline import compose_cv, plan_for, with_projects
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.compose.store import CvStore
from lazyapply_core.compose.verify.content import verify_content
from lazyapply_core.compose.vocab import build_vocabulary
from lazyapply_core.config import SHIPPED_LIMITS
from lazyapply_core.domain import (
    Evidence,
    FitReport,
    Profile,
    Role,
    SelectionPlan,
    ViolationKind,
)
from lazyapply_core.evals.cv_cost import run_cost
from lazyapply_core.evals.golden import GoldenCvCase
from lazyapply_core.evals.runner import LabelDriftError
from lazyapply_core.telemetry import Run

_FACT_KINDS = frozenset(
    {
        ViolationKind.CITATION,
        ViolationKind.NUMBER,
        ViolationKind.TERM,
        ViolationKind.DURATION,
        ViolationKind.CLAIM,
        ViolationKind.HARD_FACT,
    }
)
"""The kinds that mean the page says something the evidence does not.

``COVERAGE`` is left out on purpose: a missing bullet is a gap, reported on its
own line as ``covered``, not a falsehood. Counting it here would let one
omission read as a fabrication."""


@dataclass(frozen=True)
class CvMetrics:
    """What one CV case measured.

    Four assertions and two numbers, which is the split the design asks for:

    - ``fact_violations`` must be 0. Non-zero is a bug, not a score.
    - ``covered`` / ``expected_covered`` must be equal.
    - ``page_count`` must equal ``expect_page_count``.
    - ``cache_hits`` / ``cache_total`` must be equal on a second run.
    - ``cold_cost`` and ``warm_cost`` are reported, not targeted. Cost is a
      consequence of the design, and a target would invite tuning the one
      number that should fall out of the others.
    - ``addressed`` is reported too: how many expected requirements own a
      bullet addressed to them, which the page quota may legitimately cut.

    ``fact_violations`` sums the cold and warm runs; every other field is the
    warm run's.
    """

    role: str
    fact_violations: int
    covered: int
    expected_covered: int
    addressed: int
    page_count: int
    cache_hits: int
    cache_total: int
    cold_cost: float = 0.0
    warm_cost: float = 0.0
    expect_page_count: int = 1


def evaluate_cv(
    *,
    report: FitReport,
    role: Role,
    profile: Profile,
    evidence: Mapping[str, Evidence],
    expect_covered: Collection[str],
    composer: Composer,
    cache: BulletCache,
    store: CvStore,
    now: str,
    titles: TitleCache | None = None,
) -> CvMetrics:
    """Compose one CV and measure it. One run: call it twice for a warm one.

    ``cache_hits`` is read *before* the run, because what a run found already
    stored is what the cache did for it. Read afterwards, every run -- the
    cold one included -- would report a full hit rate.

    Raises:
        LabelDriftError: if ``expect_covered`` names a requirement the role
            does not have. Without it a stale label reads as a CV missing a
            must-have, and sends someone hunting the composer.

    The costs are left at zero: they live in the telemetry log, which this
    function has no reason to know about. ``run_cv_evals`` fills them in.
    """
    expected = set(expect_covered)
    unknown = expected - {requirement.id for requirement in role.requirements}
    if unknown:
        raise LabelDriftError(
            f"{role.title}: labelled but not in the extracted requirements "
            f"(renamed or removed): {', '.join(sorted(unknown))}"
        )

    by_id = dict(evidence)
    plan = with_projects(
        plan_for(
            report=report,
            role=role,
            profile=profile,
            evidence=by_id,
            now=now,
            limits=SHIPPED_LIMITS,
        ),
        role=role,
        profile=profile,
        evidence=by_id,
        composer=composer,
        limits=SHIPPED_LIMITS,
    )
    keys = {
        position.position_id: position_key(position, by_id=by_id, model_id=composer.model_id)
        for position in plan.positions
    }
    cache_hits = sum(1 for key in keys.values() if cache.get(key) is not None)

    result = compose_cv(
        now=now,
        limits=SHIPPED_LIMITS,
        report=report,
        role=role,
        profile=profile,
        evidence=by_id,
        composer=composer,
        cache=cache,
        store=store,
        titles=titles,
    )
    bullets = result.bullets if result.bullets is not None else _from_cache(keys, cache)
    answered = _represented(bullets, report)

    return CvMetrics(
        role=role.title,
        fact_violations=count_fact_violations(
            bullets,
            role=role,
            plan=result.plan,
            profile=profile,
            evidence=by_id,
            summary=result.summary,
        ),
        covered=len(expected & answered),
        expected_covered=len(expected),
        addressed=len(expected & _addressed(bullets)),
        page_count=result.rendered.page_count,
        cache_hits=cache_hits,
        cache_total=len(keys),
    )


@dataclass(frozen=True)
class CvEvalInput:
    """One labelled posting, already through the fit check.

    Built by the caller because the fit check needs an embedder, a store and
    an evaluator, and this module has no business knowing how any of them is
    chosen -- which is also why it can be tested without any of them.
    """

    case: GoldenCvCase
    role: Role
    report: FitReport


def run_cv_evals(
    inputs: Sequence[CvEvalInput],
    *,
    profile: Profile,
    evidence: Mapping[str, Evidence],
    composer_for: Callable[[Run], Composer],
    run_factory: Callable[[], Run],
    usage_log: Path,
    now: str,
) -> tuple[CvMetrics, ...]:
    """Compose each case twice -- cold, then warm -- and report the warm run's
    metrics with both costs.

    A scratch cache per case, deleted afterwards. The eval has to start cold
    to have a cold cost to report, and it must not read or write ``.cache/``:
    a user's real CVs would turn the cold run warm, and an eval that leaves
    its own CVs in the store would hand them back from ``lazyapply cv``.

    Each run gets its own ``Run`` and so its own telemetry id, which is what
    lets two costs be read back out of one log.
    """
    results: list[CvMetrics] = []

    for item in inputs:
        with tempfile.TemporaryDirectory() as scratch:
            cache, store = BulletCache(Path(scratch) / "bullets"), CvStore(Path(scratch) / "cvs")
            titles = TitleCache(Path(scratch) / "titles")
            runs = (run_factory(), run_factory())
            cold, warm = [
                evaluate_cv(
                    report=item.report,
                    role=item.role,
                    profile=profile,
                    evidence=evidence,
                    expect_covered=item.case.expect_covered,
                    composer=composer_for(run),
                    cache=cache,
                    store=store,
                    now=now,
                    titles=titles,
                )
                for run in runs
            ]

        results.append(
            replace(
                warm,
                role=item.case.role,
                expect_page_count=item.case.expect_page_count,
                cold_cost=run_cost(usage_log, runs[0].id),
                warm_cost=run_cost(usage_log, runs[1].id),
                fact_violations=cold.fact_violations + warm.fact_violations,
            )
        )

    return tuple(results)


def count_fact_violations(
    bullets: Mapping[str, PositionBullets],
    *,
    role: Role,
    plan: SelectionPlan,
    profile: Profile,
    evidence: Mapping[str, Evidence],
    summary: str | None = None,
) -> int:
    """How many fact-kind violations the verifiers find in ``bullets``.

    Runs the same ``verify_content`` the graph runs, with the assembled page
    so the hard-fact links are checked too. ``summary`` is ``None`` for a reused
    CV, which has none to give.
    """
    content = build_content(plan, bullets=bullets, summary="")
    violations = verify_content(
        bullets,
        role=role,
        plan=plan,
        profile=profile,
        evidence=evidence,
        vocabulary=build_vocabulary(evidence=evidence.values(), profile=profile, role=role),
        content=content,
        summary=summary,
    )
    return sum(1 for violation in violations if violation.kind in _FACT_KINDS)


def _represented(bullets: Mapping[str, PositionBullets], report: FitReport) -> set[str]:
    """The requirements whose chosen evidence reaches the page."""
    cited = {
        evidence_id
        for written in bullets.values()
        for bullet in written.bullets
        for evidence_id in bullet.evidence_ids
    }
    return {match.requirement_id for match in report.matches if cited & set(match.evidence_ids)}


def _addressed(bullets: Mapping[str, PositionBullets]) -> set[str]:
    """The requirements some bullet is directly addressed to."""
    return {b.requirement_id for written in bullets.values() for b in written.bullets}


def _from_cache(keys: Mapping[str, str], cache: BulletCache) -> dict[str, PositionBullets]:
    """The verified bullets behind a reused CV. A position the cache has lost
    is simply absent, so it shows up as lost coverage rather than as a crash."""
    found = {position_id: cache.get(key) for position_id, key in keys.items()}
    return {position_id: written for position_id, written in found.items() if written is not None}
