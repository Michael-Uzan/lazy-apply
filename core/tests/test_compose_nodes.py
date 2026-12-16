"""The nodes live in their own module, and the graph still wires them.

A split that left a stale copy behind in ``graph.py`` would pass every
existing test -- they all reach the nodes through ``build_graph``, which would
keep calling whichever copy it imported. These two assert the split actually
happened, rather than that the pipeline still works.
"""

from pathlib import Path
from typing import Any

import pytest

from conftest import NOW
from lazyapply_core.compose import graph as graph_module
from lazyapply_core.compose import nodes
from lazyapply_core.domain import CvEntry

NODE_NAMES = frozenset(
    {
        "select",
        "compose_node",
        "summarize_node",
        "assemble",
        "render",
        "verify",
        "repair",
        "recheck_coverage",
    }
)


class TestTheSplit:
    def test_the_nodes_module_owns_every_node(self) -> None:
        """Catches a split that copied the nodes into nodes.py but left them
        defined in graph.py too. The graph would import its own stale copy,
        every behavioural test would still pass, and the next edit would land
        in whichever file the author happened to open."""
        assert set(vars(nodes)) >= NODE_NAMES

        for name in NODE_NAMES:
            assert getattr(graph_module, name).__module__ == nodes.__name__

    def test_graph_py_stays_wiring(self) -> None:
        """The reason for the split, asserted rather than hoped for. Catches a
        later change that moves a node body back into graph.py, which is how
        it reached 315 lines in the first place. 130, not the 120 it was:
        the progress callback added a node table and a loop, and the
        wrapper itself lives in ``stages.py``."""
        source = Path(graph_module.__file__ or "").read_text()

        assert len(source.splitlines()) <= 130

    def test_the_state_type_and_the_bound_are_re_exported(self) -> None:
        """``ComposeState`` and ``REPAIR_LIMIT`` move to nodes.py so the import
        runs one way, but pipeline.py and the tests import them from graph.py.
        Catches a split that moves them without re-exporting, which breaks
        every caller for no reason the caller can see."""
        assert graph_module.ComposeState is nodes.ComposeState
        assert graph_module.REPAIR_LIMIT == nodes.REPAIR_LIMIT


class TestSelectSkipsASeededPlan:
    """``pipeline`` builds and quotas the plan in order to price the run, then
    seeds it into the graph's initial state. ``select`` has to leave it alone.
    """

    def test_a_plan_already_in_state_is_not_rebuilt(self, content_fixtures: dict[str, Any]) -> None:
        """Catches a select that rebuilds unconditionally. The graph would
        compose against a different plan object than the one that was priced
        and gated, so the estimate would describe a run that never happened --
        and --max-spend would be guarding the wrong thing."""
        from lazyapply_core.compose.nodes import select

        plan = content_fixtures["plan"]
        trimmed = plan.model_copy(update={"positions": plan.positions[:1]})

        result = select(
            {
                "plan": trimmed,
                "report": content_fixtures["report"],
                "role": content_fixtures["role"],
                "profile": content_fixtures["profile"],
                "evidence": content_fixtures["by_id"],
                "now": NOW,
            }
        )

        assert result == {}

    def test_an_empty_state_still_builds_the_plan(self, content_fixtures: dict[str, Any]) -> None:
        """The skip must key on presence, not on truthiness or on a key being
        declared. Catches a guard written as `if "plan" in state`, which on a
        TypedDict(total=False) is the same test but becomes wrong the moment
        anything seeds the key with None."""
        from lazyapply_core.compose.nodes import select

        result = select(
            {
                "report": content_fixtures["report"],
                "role": content_fixtures["role"],
                "profile": content_fixtures["profile"],
                "evidence": content_fixtures["by_id"],
                "now": NOW,
            }
        )

        assert result["plan"].positions

    def test_select_reads_now_from_state(self, content_fixtures: dict[str, Any]) -> None:
        """Catches a fallback to the clock, which would make the graph plan a
        different CV from the one pipeline priced and gated."""
        from lazyapply_core.compose.nodes import select

        state: dict[str, Any] = {
            "report": content_fixtures["report"],
            "role": content_fixtures["role"],
            "profile": content_fixtures["profile"],
            "evidence": content_fixtures["by_id"],
        }

        with pytest.raises(KeyError):
            select(state)  # type: ignore[arg-type]

        result = select({**state, "now": "2099-01"})  # type: ignore[typeddict-item]
        assert [c.label for c in result["plan"].cut] == ["Orchid Labs"]


class TestBulletsOf:
    def test_a_trimmed_line_is_not_kept_by_an_identical_line_answering_another_requirement(
        self,
    ) -> None:
        """Catches a join on text alone: two requirements answered by the same
        sentence, one trimmed away, and coverage would still count both."""
        from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
        from lazyapply_core.domain import CvBullet, CvContent

        def composed(requirement_id: str) -> ComposedBullet:
            return ComposedBullet(
                requirement_id=requirement_id, evidence_ids=["ev_a__b"], text="Same words."
            )

        written = {"p": PositionBullets(bullets=[composed("a"), composed("b")])}
        content = CvContent(
            summary="s",
            experience=(
                CvEntry(
                    label="P",
                    period="2020",
                    detail="",
                    bullets=(
                        CvBullet(
                            text="Same words.",
                            rank=0,
                            requirement_id="a",
                            evidence_ids=("ev_a__b",),
                        ),
                    ),
                ),
            ),
        )

        kept = nodes._bullets_of(content, written)

        assert [b.requirement_id for b in kept["p"].bullets] == ["a"]
