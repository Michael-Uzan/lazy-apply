"""Which progress stage each graph node reports, and the wrapper that says so.

Out of ``graph.py`` because that module is held to wiring
(``test_graph_py_stays_wiring``), and out of ``nodes.py`` because a node that
announced itself would know it is being watched. Wrapping keeps every node
exactly as it was, so the suite tests the nodes with no callback at all.

``repair`` and ``fill`` report WRITING: both ask the model for prose again.
"""

from __future__ import annotations

from collections.abc import Callable

from lazyapply_core.domain import Progress, Stage

NODE_STAGES: dict[str, Stage] = {
    "select": Stage.PLANNING,
    "compose": Stage.WRITING,
    "summarize": Stage.WRITING,
    "repair": Stage.WRITING,
    "fill": Stage.WRITING,
    "assemble": Stage.VERIFYING,
    "verify": Stage.VERIFYING,
    "coverage": Stage.VERIFYING,
    "render": Stage.FITTING,
    "persist": Stage.SAVING,
}
"""Node name -> the stage shown while it runs. A node missing here is a
``KeyError`` at graph build time, not a silent gap on the dashboard."""


def announcing[S](name: str, node: Callable[[S], S], progress: Progress) -> Callable[[S], S]:
    """``node``, telling ``progress`` its stage before it runs."""
    stage = NODE_STAGES[name]

    def announced(state: S) -> S:
        progress(stage)

        return node(state)

    return announced
