"""The composer as a graph.

These tests go through the compiled graph rather than calling the node
functions, because wiring is the only thing that module adds -- the work
inside each node is already tested in its own file. A test that called the
nodes directly would pass against a graph with an edge missing.
"""

from pathlib import Path
from typing import Any

import pytest

from conftest import NOW
from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.cache import BulletCache
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.pipeline import compose_cv
from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary
from lazyapply_core.compose.store import CvStore
from lazyapply_core.domain import Profile, Role, Verdict
from test_compose_cache import _Ungrounded


def inputs(fixtures: dict[str, Any]) -> dict[str, Any]:
    return {
        "report": fixtures["report"],
        "role": fixtures["role"],
        "profile": fixtures["profile"],
        "evidence": {ev.evidence_id: ev for ev in fixtures["evidence"]},
        "now": NOW,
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


class TestReuse:
    """The whole-CV store, which is what makes a repeated run actually free.

    The hit is decided in ``pipeline`` rather than inside the graph, before
    the cost estimate runs. Deciding it in a graph node would mean pricing
    and gating a run that is about to make no calls at all -- the estimate
    is computed before ``invoke``, so a node could not get in front of it.
    """

    def test_a_repeated_run_returns_the_stored_pdf_and_calls_nothing(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """The slice's deliverable: a second run costs nothing. Catches a
        store that is written but never consulted -- which looks identical
        from the output and pays full price every time."""
        args = _reusable(fit_fixtures_strong, tmp_path)

        original = compose_cv(composer=FakeComposer(), **args)
        assert not original.reused

        second = FakeComposer()
        again = compose_cv(composer=second, **args)

        assert again.reused
        assert (second.positions, second.summaries) == (0, 0)
        assert again.rendered.pdf == original.rendered.pdf

    def test_a_reused_run_is_priced_at_nothing(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches a reuse path that returns the cold estimate, which would
        print a price for a run that made no calls -- and would let
        --max-spend refuse a CV that costs zero."""
        args = _reusable(fit_fixtures_strong, tmp_path)
        compose_cv(composer=FakeComposer(), **args)

        again = compose_cv(composer=FakeComposer(), **args)

        assert again.estimate.calls == 0
        assert again.estimate.worst_case_usd == 0.0

    def test_a_reused_run_is_not_refused_by_a_spend_limit(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """The gate must not stand between a user and a CV that is already
        written. Catches a reuse check placed after the estimate."""
        args = _reusable(fit_fixtures_strong, tmp_path)
        compose_cv(composer=FakeComposer(), **args)

        again = compose_cv(composer=FakeComposer(), max_spend=0.0, **args)

        assert again.reused

    def test_a_changed_profile_version_does_not_reuse(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """plan_key folds in profile_version, so correcting a date in
        profile.json must invalidate every stored CV. Catches a key built
        from the positions alone, which would keep serving a CV carrying the
        old date.

        The bullets are still served from the bullet cache, and that is the
        point rather than a leak: ``position_key`` folds in the cited
        evidence and the model, not the profile, because a corrected
        employment date changes the page's header and no bullet's prose. The
        two keys invalidate different things on purpose -- so this run
        re-renders and re-summarises for free rather than repaying for every
        line on the page.
        """
        args = _reusable(fit_fixtures_strong, tmp_path)
        first = compose_cv(composer=FakeComposer(), **args)

        report = fit_fixtures_strong["report"]
        moved = report.model_copy(update={"profile_version": "0" * 16})

        composer = FakeComposer()
        result = compose_cv(composer=composer, **{**args, "report": moved})

        assert not result.reused
        assert result.plan_key != first.plan_key
        assert composer.summaries == 1
        assert composer.positions == 0

    def test_a_stored_cv_carries_a_manifest_naming_the_posting(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches a persist step that writes the PDF and skips the manifest,
        which would make every stored CV unreusable on the next run (the
        store treats a missing manifest as a miss) -- a cache that silently
        never hits."""
        args = _reusable(fit_fixtures_strong, tmp_path)
        store = args["store"]

        result = compose_cv(composer=FakeComposer(), **args)

        stored = store.get(result.plan_key)
        assert stored is not None
        assert stored.manifest.role_title == fit_fixtures_strong["role"].title
        assert stored.manifest.bullets

    def test_the_stored_html_renders_back_to_the_stored_pdf(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """The pair is kept so a stored CV can be diffed by hand, so the two
        files must come from the same render pass. Asserted by rendering the
        stored markup again, which is the only check that actually proves it.

        Catches a persist that re-assembles from ``content`` rather than
        storing the markup that was measured: the trim loop drops bullets
        between renders, so a rebuild can describe a page the PDF never had.
        """
        args = _reusable(fit_fixtures_strong, tmp_path)

        result = compose_cv(composer=FakeComposer(), **args)

        from lazyapply_core.compose.render.weasy import render_pdf

        stored = args["store"].get(result.plan_key)

        assert stored is not None
        assert render_pdf(stored.html).pdf == stored.pdf

    def test_the_stored_content_is_the_content_the_stored_html_was_built_from(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """Assembling the stored content gives the stored markup, with or
        without the hobbies line (the render loop may have dropped it).

        Catches a persist that stores the content ``select`` built rather than
        the one the trim loop and the project fill ended on: it round-trips
        through JSON without complaint and re-renders to a different page,
        which is the page a revision would then start from.
        """
        from lazyapply_core.compose.render.assemble import assemble

        args = _reusable(fit_fixtures_strong, tmp_path)

        result = compose_cv(composer=FakeComposer(), **args)

        stored = args["store"].get(result.plan_key)
        profile = fit_fixtures_strong["profile"]
        without_hobbies = profile.model_copy(update={"hobbies": ""})

        assert stored is not None
        assert stored.html in {
            assemble(profile, stored.content),
            assemble(without_hobbies, stored.content),
        }

    def test_a_failed_run_stores_nothing(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches a persist reached from a failed content check, which would
        store a CV whose verdict the page does not justify and then serve it
        free forever."""
        args = _reusable(fit_fixtures_strong, tmp_path)

        with pytest.raises(CompositionError):
            compose_cv(composer=_Ungrounded(), **args)

        cvs = tmp_path / "cvs"
        assert not cvs.exists() or not any(cvs.iterdir())

    def test_a_cv_that_fails_a_layout_check_stores_nothing(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches an unconditional edge into persist. This failure happens
        after render, so the run above never reaches it: the first run raised
        and the second returned the same over-long page as a successful
        reuse."""
        args = _reusable(fit_fixtures_strong, tmp_path)

        for _ in range(2):
            with pytest.raises(CompositionError, match="could not be laid out"):
                compose_cv(composer=_OverlongSummary(), **args)

    def test_no_store_composes_every_time(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """``store=None`` is the default and must behave exactly as before.
        Catches a change that made the store mandatory, or a persist that
        crashes without one."""
        args = {**inputs(fit_fixtures_strong), "cache": BulletCache(tmp_path / "bullets")}

        first = compose_cv(composer=FakeComposer(), **args)
        second = FakeComposer()
        again = compose_cv(composer=second, **args)

        assert not first.reused and not again.reused
        assert second.summaries == 1


class TestSummaryOpening:
    def test_the_page_summary_starts_with_the_declared_years_once(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """Catches a pipeline that never picks, or a node that never joins."""
        result = compose_cv(composer=FakeComposer(), **inputs(fit_fixtures_strong))

        opening = "Full-Stack & AI Engineer with 8+ years of experience"
        assert result.plan.summary_opening == opening
        assert result.summary is not None
        assert result.summary.startswith(opening)
        assert result.summary.count(opening) == 1


class _OverlongSummary(FakeComposer):
    """Grounded bullets, and a summary far past its line budget."""

    def write_summary(
        self,
        bullets: tuple[ComposedBullet, ...],
        *,
        role: Role,
        profile: Profile,
        opening: str = "",
    ) -> ComposedSummary:
        return ComposedSummary(text="engineering " * 120)


def _reusable(fixtures: dict[str, Any], tmp_path: Path) -> dict[str, Any]:
    return {
        **inputs(fixtures),
        "cache": BulletCache(tmp_path / "bullets"),
        "store": CvStore(tmp_path / "cvs"),
    }
