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
the render loop puts on its own cycle -- a model that cannot ground a claim
will not ground it on a later ask. ``fill`` runs after ``render``.
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.nodes import (
    REPAIR_LIMIT,
    ComposeState,
    assemble,
    compose_node,
    fill_node,
    persist,
    recheck_coverage,
    render,
    repair,
    select,
    summarize_node,
    verify,
)
from lazyapply_core.compose.stages import announcing
from lazyapply_core.domain import Progress, no_progress

__all__ = ["REPAIR_LIMIT", "ComposeState", "build_graph"]


def build_graph(composer: Composer, progress: Progress = no_progress) -> Any:
    """Compile the graph. ``composer`` is closed over, not held in state.

    ``progress`` is told each node's stage before it runs (``stages.py``).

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

    nodes = {
        "select": select,
        "compose": compose_node(composer),
        "summarize": summarize_node(composer),
        "assemble": assemble,
        "verify": verify,
        "repair": repair,
        "render": render,
        "fill": fill_node(composer),
        "coverage": recheck_coverage,
        "persist": persist,
    }
    for name, node in nodes.items():
        graph.add_node(name, announcing(name, node, progress))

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
    graph.add_edge("render", "fill")
    graph.add_edge("fill", "coverage")
    graph.add_conditional_edges("coverage", after_coverage, {"persist": "persist", "give_up": END})
    graph.add_edge("persist", END)

    return graph.compile()


def after_coverage(state: ComposeState) -> str:
    """Only a clean page is stored. This edge was unconditional once, and a
    failed CV came back on the next run as a successful reuse."""
    return "give_up" if state.get("violations") else "persist"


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
