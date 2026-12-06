"""The graph's nodes. One per step of the pipeline.

Separated from ``graph.py`` so that module stays wiring. The shape of the
pipeline is the thing a reader opens it to find out, and it was buried under
two hundred lines of node bodies.

Every node is thin on purpose. Each delegates to a function that is already
unit-tested without LangGraph -- ``build_plan``, ``build_content``,
``render_to_fit``, ``verify_content`` -- so the suite never needs a graph to
test the work, and this module never becomes the place the work lives.

``ComposeState`` and ``REPAIR_LIMIT`` live here rather than next to the wiring
for one reason: the import has to run one way. The nodes need the state type
and the graph needs the nodes, so the state type travels with the nodes and
``graph.py`` re-exports both for the call sites that already import them from
there.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypedDict

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.compose.quota import apply_quota
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.compose.verify.content import verify_content
from lazyapply_core.compose.vocab import build_vocabulary
from lazyapply_core.domain import (
    CvContent,
    Evidence,
    FitReport,
    Profile,
    Role,
    SelectionPlan,
    Violation,
)

REPAIR_LIMIT = 1
"""How many times a failing position may be re-composed.

A bound, not a retry budget. A model that could not ground its claim when
told exactly which claim was wrong will not ground it on the third ask, and
spending a call to find that out costs money and hides the failure behind a
CV that happens to pass on a later round for a different reason.
"""


class ComposeState(TypedDict, total=False):
    """Everything the graph reads and writes.

    ``total=False`` because the input keys are set by the caller and the rest
    are filled by nodes as they run. A node that reads a key an earlier node
    sets uses ``state["key"]`` -- a KeyError there is a missing edge, which is
    exactly the failure worth crashing on.
    """

    # --- set by the caller --------------------------------------------------
    report: FitReport
    role: Role
    profile: Profile
    evidence: dict[str, Evidence]

    # --- filled by nodes ----------------------------------------------------
    plan: SelectionPlan
    bullets: dict[str, PositionBullets]
    summary: str
    content: CvContent
    rendered: RenderedCv
    violations: tuple[Violation, ...]
    repairs: int
    trims: int


def select(state: ComposeState) -> ComposeState:
    """Decide what will be written, before anything is.

    Returns ``{}`` when the state already carries a plan. ``pipeline`` builds
    and quotas one in order to price the run before spending anything, and
    rebuilding it here would compose against a different object than the one
    that was priced -- the same skip-what-is-already-written rule
    ``compose_node`` has had since slice 5.

    Two stages otherwise, deliberately separate. ``build_plan`` groups the matched
    requirements by employer and sources each heading's hard facts;
    ``apply_quota`` then cuts each position to what the page holds. The cut
    belongs here rather than inside ``build_plan`` so that grouping can be
    tested without a page budget quietly deciding the answer -- and it
    belongs *before* ``compose_node`` so the model is never paid to write a
    bullet the trim loop would discard.
    """
    if state.get("plan") is not None:
        return {}

    plan = build_plan(
        report=state["report"],
        role=state["role"],
        profile=state["profile"],
        evidence=tuple(state["evidence"].values()),
    )
    return {"plan": plan.model_copy(update={"positions": apply_quota(plan.positions)})}


def compose_node(composer: Composer) -> Callable[[ComposeState], ComposeState]:
    """One model call per position -- skipping any already written.

    The skip is what makes slice 7's repair and slice 8's bullet cache drop
    in without touching this node: repair clears only the failing positions
    from ``bullets`` and routes back here, and the cache pre-fills the ones it
    already has.
    """

    def compose(state: ComposeState) -> ComposeState:
        written = dict(state.get("bullets") or {})
        for position in state["plan"].positions:
            if position.position_id in written:
                continue
            written[position.position_id] = composer.write_position(
                position,
                evidence=state["evidence"],
                profile=state["profile"],
                role=state["role"],
            )
        return {"bullets": written}

    return compose


def summarize_node(composer: Composer) -> Callable[[ComposeState], ComposeState]:
    """One call, last, seeing the bullets that were actually written."""

    def summarize(state: ComposeState) -> ComposeState:
        bullets = tuple(
            bullet for written in state["bullets"].values() for bullet in written.bullets
        )
        written = composer.write_summary(bullets, role=state["role"], profile=state["profile"])
        return {"summary": written.text}

    return summarize


def assemble(state: ComposeState) -> ComposeState:
    """Join the plan's facts with the model's prose."""
    return {
        "content": build_content(state["plan"], bullets=state["bullets"], summary=state["summary"])
    }


def render(state: ComposeState) -> ComposeState:
    """Lay the page out, trimming the weakest bullet until it fits.

    ``render_to_fit`` is imported here rather than at module scope because it
    reaches WeasyPrint, whose native libraries are off the loader's default
    search path on Apple Silicon -- so a module-level import would load them
    (and on failure relaunch the whole process) for every command, since
    ``cli/__init__`` imports ``cv.py`` to register it and ``cv.py`` reaches
    this module. Same reason the CLI defers its own WeasyPrint import; there
    is a test asserting the import stays out.
    """
    from lazyapply_core.compose.render.loop import render_to_fit

    result = render_to_fit(state["profile"], state["content"])
    return {
        "rendered": result.rendered,
        "content": result.content,
        "trims": result.trims,
        "violations": result.violations,
    }


def verify(state: ComposeState) -> ComposeState:
    """Every content check, before anything is rendered.

    Before, because a CV that fails fact-checking should not cost a render,
    and because an early repair is cheaper than a late one.
    """
    vocabulary = build_vocabulary(
        evidence=state["evidence"].values(),
        profile=state["profile"],
        role=state["role"],
    )
    return {
        "violations": verify_content(
            state["bullets"],
            role=state["role"],
            plan=state["plan"],
            profile=state["profile"],
            evidence=state["evidence"],
            vocabulary=vocabulary,
            content=state["content"],
        )
    }


def repair(state: ComposeState) -> ComposeState:
    """Forget the failing positions so ``compose`` writes them again.

    Clearing the entries rather than calling the composer here is what keeps
    ``compose`` the only node that talks to a model: one place to count calls,
    one place the cache hooks into. ``compose``'s skip-what-is-written rule
    does the rest.

    Only the failing positions are cleared. That is the saving the
    per-position granularity exists for, and the reason ``Violation`` carries
    a ``position_id``.
    """
    failing = {v.position_id for v in state["violations"] if v.position_id}
    kept = {pid: written for pid, written in state["bullets"].items() if pid not in failing}
    return {"bullets": kept, "repairs": state.get("repairs", 0) + 1}


def recheck_coverage(state: ComposeState) -> ComposeState:
    """Coverage again, after trimming.

    Content verification runs before render; ``trim`` drops bullets after it.
    Rank makes losing the last line behind a met must-have unlikely -- that
    line is rank 0 and dropped last -- but unlikely is not impossible, and a
    page whose verdict it no longer justifies must not ship.
    """
    return {
        "violations": (
            *state.get("violations", ()),
            *verify_content(
                _bullets_of(state["content"], state["bullets"]),
                role=state["role"],
                plan=state["plan"],
                profile=state["profile"],
                evidence=state["evidence"],
                vocabulary=frozenset(),
            ),
        )
    }


def _bullets_of(
    content: CvContent, written: dict[str, PositionBullets]
) -> dict[str, PositionBullets]:
    """The written bullets, narrowed to the lines still on the page.

    Trimming removes ``CvBullet``s, which carry no requirement id -- the
    coverage check needs ``ComposedBullet``s, which do. Matching on the text
    is how the two are joined, and the text is exactly what trim never
    changes: it drops whole bullets and never rewrites one.
    """
    surviving = {bullet.text for bullet in content.all_bullets}
    return {
        position_id: PositionBullets(bullets=[b for b in bullets.bullets if b.text in surviving])
        for position_id, bullets in written.items()
    }
