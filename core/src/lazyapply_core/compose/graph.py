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
from lazyapply_core.domain import (
    CvContent,
    Evidence,
    FitReport,
    Profile,
    Role,
    SelectionPlan,
    Violation,
)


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
    graph.add_node("render", render)

    graph.add_edge(START, "select")
    graph.add_edge("select", "compose")
    graph.add_edge("compose", "summarize")
    graph.add_edge("summarize", "assemble")
    graph.add_edge("assemble", "render")
    graph.add_edge("render", END)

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
