"""The composer as a graph.

These tests go through the compiled graph rather than calling the node
functions, because wiring is the only thing that module adds -- the work
inside each node is already tested in its own file. A test that called the
nodes directly would pass against a graph with an edge missing.
"""

from typing import Any

import pytest

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.pipeline import compose_cv
from lazyapply_core.domain import Verdict


def inputs(fixtures: dict[str, Any]) -> dict[str, Any]:
    return {
        "report": fixtures["report"],
        "role": fixtures["role"],
        "profile": fixtures["profile"],
        "evidence": {ev.evidence_id: ev for ev in fixtures["evidence"]},
    }


class TestEndToEnd:
    def test_a_generate_verdict_produces_a_one_page_pdf(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The slice's deliverable, offline. Catches any missing edge: a graph
        whose render node is unreachable returns a state with no `rendered`."""
        composer = FakeComposer()
        result = compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert result.rendered.page_count == 1
        assert result.rendered.pdf.startswith(b"%PDF")

    def test_one_model_call_per_position_plus_one_summary(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The composition granularity the design chose. Catches a per-bullet
        implementation (many more calls) and a whole-CV one (a single call),
        both of which would defeat the bullet cache in slice 8."""
        composer = FakeComposer()
        result = compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert composer.positions == len(result.plan.positions)
        assert composer.summaries == 1

    def test_the_summary_is_written_after_the_bullets(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """ "The summary call runs last so it can see the bullets that were
        actually chosen." Catches an edge order that summarises first, which
        would promise content the page does not go on to show."""

        class RecordingComposer(FakeComposer):
            def __init__(self) -> None:
                super().__init__()
                self.order: list[str] = []

            def write_position(self, position: Any, **kwargs: Any) -> Any:
                self.order.append("position")
                return super().write_position(position, **kwargs)

            def write_summary(self, bullets: Any, **kwargs: Any) -> Any:
                self.order.append(f"summary({len(bullets)})")
                return super().write_summary(bullets, **kwargs)

        composer = RecordingComposer()
        compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert composer.order[-1].startswith("summary(")
        assert composer.order[-1] != "summary(0)"

    def test_the_result_carries_the_plan_and_the_bullets(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """Slice 8 persists both into a manifest. Catches a result that
        returns the PDF alone, which would make the manifest unbuildable
        without re-running the graph."""
        result = compose_cv(composer=FakeComposer(), **inputs(fit_fixtures_strong))

        assert result.plan.positions
        assert set(result.bullets) == {p.position_id for p in result.plan.positions}
        assert result.summary


class TestGate:
    def test_a_skip_verdict_never_reaches_the_composer(
        self, fit_fixtures_weak: dict[str, Any]
    ) -> None:
        """ "A CV is produced only on GENERATE." Catches a gate that runs the
        graph and discards the result -- which would spend real money on a
        posting the system has already said no to."""
        assert fit_fixtures_weak["report"].verdict is Verdict.SKIP
        composer = FakeComposer()

        with pytest.raises(CompositionError, match="skip"):
            compose_cv(composer=composer, **inputs(fit_fixtures_weak))

        assert composer.positions == 0

    def test_the_gate_names_the_verdict_it_refused(self, fit_fixtures_weak: dict[str, Any]) -> None:
        """The user has to know which of the three verdicts stopped them.
        Catches a bare "cannot compose"."""
        with pytest.raises(CompositionError, match="skip"):
            compose_cv(composer=FakeComposer(), **inputs(fit_fixtures_weak))


class TestQuotaIsApplied:
    """The quota has to be *in* the pipeline, not merely implemented.

    ``quota.py`` is unit-tested on its own, and all of it would still pass if
    nothing ever called it. These two tests are the ones that fail if the
    ``select`` node stops applying it -- which is a live risk, because the cut
    used to live in ``build_plan`` and was moved out of it.
    """

    def test_no_position_exceeds_its_ceiling(self, fit_fixtures_strong: dict[str, Any]) -> None:
        from lazyapply_core.compose.quota import limit_for

        result = compose_cv(composer=FakeComposer(), **inputs(fit_fixtures_strong))
        by_recency = sorted(result.plan.positions, key=lambda p: p.period, reverse=True)

        for index, position in enumerate(by_recency):
            assert len(position.entries) <= limit_for(index, position.kind)

    def test_every_bullet_brings_a_block_the_others_did_not(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The repetition the first real CV showed, caught end to end: five
        bullets restating one dashboard migration because five requirements
        had selected that block.

        "At least one block no earlier entry claimed" rather than "no
        repeated ids anywhere" -- an entry drawing on a written-about block
        *and* a fresh one is allowed, and asserting strict uniqueness would
        fail on a plan the quota is right to keep.
        """
        result = compose_cv(composer=FakeComposer(), **inputs(fit_fixtures_strong))

        for position in result.plan.positions:
            claimed: set[str] = set()
            for entry in position.entries:
                assert not claimed.issuperset(entry.evidence_ids), (
                    f"{position.position_id}/{entry.requirement_id} says nothing new"
                )
                claimed.update(entry.evidence_ids)
