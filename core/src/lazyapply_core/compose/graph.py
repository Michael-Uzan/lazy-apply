"""The composer as a LangGraph graph.

Why a graph and not a chain: two of the steps are cycles. Content
verification can send failing positions back to the composer (once, in slice
7), and the render loop can drop a bullet and lay the page out again (up to
five times). A chain expresses neither, and expressing them as nested
``while`` loops inside one function is how control flow stops being
inspectable.

The nodes are deliberately thin. Every one delegates to a function that is
already unit-tested without LangGraph -- ``build_plan``, ``build_content``,
``render_to_fit`` -- so this module stays wiring, and the suite never needs a
graph to test the work. The trim cycle in particular lives inside
``render.loop``, which predates the graph and is tested on its own; the graph
calls it as one node rather than re-expressing its five iterations as five
edges.

The gate is *not* a node. It lives in ``pipeline.compose_cv``, because a
first node that can end the run with no output would make every later node's
state optional -- and the CLI already has the gap list from ``fit`` to print.

Content verification is the third cycle: ``verify`` can send failing
positions back through ``compose`` once (``REPAIR_LIMIT``), the same bound
``after_verify`` enforces for the same reason the render loop bounds its own
cycle at five -- a model that cannot ground a claim will not ground it on a
later ask either, and asking anyway spends money to find that out.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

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


def build_graph(composer: Composer) -> Any:
    """Compile the graph. ``composer`` is closed over, not held in state.

    A Composer in the state would be a live object inside a value LangGraph
    checkpoints and serialises. It is a dependency, not data.

    ``graph`` is annotated ``Any`` deliberately. ``StateGraph``'s generics do
    not carry the state type through ``add_node``, so registering a node
    typed ``Callable[[ComposeState], ComposeState]`` is rejected against its
    ``_Node[Never]`` union -- a seam problem, not a mistake in the nodes.
    Every node function is fully typed where it is defined, which is where
    the typing is worth having; narrowing it here would only mean two
    ``type: ignore`` comments saying the same thing less clearly.
    """
    graph: Any = StateGraph(ComposeState)

    graph.add_node("select", select)
    graph.add_node("compose", compose_node(composer))
    graph.add_node("summarize", summarize_node(composer))
    graph.add_node("assemble", assemble)
    graph.add_node("verify", verify)
    graph.add_node("repair", repair)
    graph.add_node("render", render)
    graph.add_node("coverage", recheck_coverage)

    graph.add_edge(START, "select")
    graph.add_edge("select", "compose")
    graph.add_edge("compose", "summarize")
    graph.add_edge("summarize", "assemble")
    graph.add_edge("assemble", "verify")
    graph.add_conditional_edges(
        "verify",
        after_verify,
        {"render": "render", "repair": "repair", "give_up": END},
    )
    graph.add_edge("repair", "compose")
    graph.add_edge("render", "coverage")
    graph.add_edge("coverage", END)

    return graph.compile()


def select(state: ComposeState) -> ComposeState:
    """Decide what will be written, before anything is.

    Two stages, deliberately separate. ``build_plan`` groups the matched
    requirements by employer and sources each heading's hard facts;
    ``apply_quota`` then cuts each position to what the page holds. The cut
    belongs here rather than inside ``build_plan`` so that grouping can be
    tested without a page budget quietly deciding the answer -- and it
    belongs *before* ``compose_node`` so the model is never paid to write a
    bullet the trim loop would discard.
    """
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


def after_verify(state: ComposeState) -> str:
    """Clean content renders; failed content repairs once, then gives up.

    A violation with no ``position_id`` cannot be repaired -- it belongs to
    the page rather than to a position, and the only content kind like that
    is ``COVERAGE``: a missing bullet is not a wrongly-written one, and asking
    the composer again for a line it already declined to write spends a call
    on the same answer.
    """
    violations = state.get("violations") or ()
    if not violations:
        return "render"
    repairable = any(v.position_id for v in violations)
    if repairable and state.get("repairs", 0) < REPAIR_LIMIT:
        return "repair"
    return "give_up"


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
