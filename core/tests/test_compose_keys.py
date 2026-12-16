"""Cache keys. Exact hashes, never a similarity threshold.

A false reuse means sending a CV aimed at a different job -- far worse than
spending a fraction of a cent. So reuse is decided by equality, and similarity
is demoted to a display hint the user confirms.
"""

from lazyapply_core.compose.keys import normalize_requirement, plan_key, position_key
from lazyapply_core.domain import EvidenceKind


class TestNormalization:
    def test_wording_differences_collapse(self) -> None:
        a = normalize_requirement("5+ years React")
        b = normalize_requirement("5 years of experience with React")
        assert a == b

    def test_genuinely_different_requirements_do_not_collapse(self) -> None:
        assert normalize_requirement("5 years React") != normalize_requirement("5 years Vue")

    def test_case_and_punctuation_are_ignored(self) -> None:
        assert normalize_requirement("React.js!") == normalize_requirement("react js")


class TestPositionKey:
    def test_is_stable_across_runs(self, plan_fixtures) -> None:
        """Weak by itself -- a pure function returning the same value twice is
        nearly tautological. It earns its place only alongside the tests
        below that pin down *what* the stable value depends on."""
        first = position_key(plan_fixtures["position"], **plan_fixtures["key_args"])
        second = position_key(plan_fixtures["position"], **plan_fixtures["key_args"])
        assert first == second

    def test_changes_when_the_evidence_text_changes(self, plan_fixtures) -> None:
        """content_hash is in the key, so rewording a block repays for it.

        Catches an implementation that keys only on evidence_id (never
        looking at by_id at all) -- that version would also be stable across
        runs, but would wrongly reuse a bullet after the cited evidence was
        reworded.
        """
        before = position_key(plan_fixtures["position"], **plan_fixtures["key_args"])
        args = {**plan_fixtures["key_args"]}
        args["by_id"] = plan_fixtures["reworded_by_id"]
        assert position_key(plan_fixtures["position"], **args) != before

    def test_does_not_change_when_unrelated_evidence_changes(self, plan_fixtures) -> None:
        """Pairs with the test above: only the *cited* evidence should move
        the key. Catches an implementation that hashes every value in
        ``by_id`` indiscriminately (e.g. the whole dict's repr) instead of
        just the entries this position actually cites -- that version would
        also change under the reworded-citation test above, but would
        additionally bust the cache for a position that never touched the
        edited evidence.
        """
        before = position_key(plan_fixtures["position"], **plan_fixtures["key_args"])
        args = {**plan_fixtures["key_args"]}
        args["by_id"] = plan_fixtures["unrelated_reworded_by_id"]
        assert position_key(plan_fixtures["position"], **args) == before

    def test_changes_when_the_model_changes(self, plan_fixtures) -> None:
        """Catches an implementation that drops ``model_id`` from the key --
        it would still change under the evidence-text test above, but would
        wrongly reuse a bullet composed by a different model."""
        before = position_key(plan_fixtures["position"], **plan_fixtures["key_args"])
        args = {**plan_fixtures["key_args"], "model_id": "claude-opus-5"}
        assert position_key(plan_fixtures["position"], **args) != before

    def test_changes_when_the_prompts_change(self, plan_fixtures) -> None:
        """Catches a key that drops the prompt fingerprint -- the hole a
        hand-bumped version number left open, when a branch changed both
        compose prompts and stored bullets would have been reused."""
        before = position_key(plan_fixtures["position"], **plan_fixtures["key_args"])
        args = {**plan_fixtures["key_args"], "prompts": "other-prompts"}
        assert position_key(plan_fixtures["position"], **args) != before


class TestPlanKey:
    def test_changes_when_the_profile_changes(self, plan_fixtures) -> None:
        """Catches an implementation that omits ``profile_version`` -- it
        would still change under the template-version test below, but would
        wrongly reuse a CV after the profile's hard facts changed."""
        plan = plan_fixtures["plan"]
        before = plan_key(plan, **plan_fixtures["plan_key_args"])
        moved = plan.model_copy(update={"profile_version": "0000000000000000"})
        assert plan_key(moved, **plan_fixtures["plan_key_args"]) != before

    def test_changes_when_the_template_version_changes(self, plan_fixtures) -> None:
        """Editing the template must invalidate every stored CV. Catches an
        implementation that omits ``template_version`` from the key."""
        before = plan_key(plan_fixtures["plan"], **plan_fixtures["plan_key_args"])
        args = {**plan_fixtures["plan_key_args"], "template_version": 99}
        assert plan_key(plan_fixtures["plan"], **args) != before

    def test_changes_when_a_headings_year_tagline_or_ai_label_changes(self, plan_fixtures) -> None:
        """Catches a key built only from bullets and evidence hashes: a project
        heading's year, tagline and AI label are not in either, so editing one
        would return the stored CV with the old heading."""
        plan = plan_fixtures["plan"]
        first, *rest = plan.positions
        project = first.model_copy(update={"kind": EvidenceKind.PROJECT})
        before = plan_key(
            plan.model_copy(update={"positions": (project, *rest)}),
            **plan_fixtures["plan_key_args"],
        )
        for field in ("period", "detail", "ai"):
            edited = plan.model_copy(
                update={"positions": (project.model_copy(update={field: "changed"}), *rest)}
            )
            assert plan_key(edited, **plan_fixtures["plan_key_args"]) != before, field

    def test_position_order_does_not_change_the_key_but_a_different_set_does(
        self, plan_fixtures
    ) -> None:
        """The same set of positions is the same CV, whatever order they were
        grouped in -- but a genuinely different set of positions is a
        different CV. Asserting only the reversed case would also pass under
        a ``plan_key`` that ignores positions entirely and returns a
        constant; asserting only the truncated case would also pass under a
        ``plan_key`` that is sensitive to position *order* (e.g. hashes the
        tuple without sorting first). Both are needed to pin down the real
        behaviour: order-independent, but content-sensitive.
        """
        plan = plan_fixtures["plan"]
        assert len(plan.positions) >= 2, (
            "fixture must have >1 position for this test to mean anything"
        )

        before = plan_key(plan, **plan_fixtures["plan_key_args"])

        reversed_plan = plan.model_copy(update={"positions": tuple(reversed(plan.positions))})
        assert plan_key(reversed_plan, **plan_fixtures["plan_key_args"]) == before

        truncated_plan = plan.model_copy(update={"positions": plan.positions[:-1]})
        assert plan_key(truncated_plan, **plan_fixtures["plan_key_args"]) != before

    def test_does_not_change_when_a_display_only_field_changes(self, plan_fixtures) -> None:
        """Pairs with the sensitivity tests above: a position's ``label`` and
        ``detail`` are display text, not identity, and a reuse decision must
        not depend on them. A ``plan_key`` that folded every ``PositionPlan``
        field indiscriminately into its hash input (e.g. hashing each
        position's ``repr()``) would pass every sensitivity test above --
        profile, template version, the position set -- while still wrongly
        invalidating the cache the moment a label or job title was reworded
        with no change to what was actually selected to write about.
        """
        plan = plan_fixtures["plan"]
        before = plan_key(plan, **plan_fixtures["plan_key_args"])

        relabelled = plan.model_copy(
            update={
                "positions": (
                    plan.positions[0].model_copy(
                        update={"label": "Totally Different Label", "detail": "Different Title"}
                    ),
                    *plan.positions[1:],
                )
            }
        )
        assert plan_key(relabelled, **plan_fixtures["plan_key_args"]) == before


class TestSummaryOpeningInPlanKey:
    def test_a_new_year_of_experience_is_a_new_cv(self, plan_fixtures) -> None:
        """Catches a stored CV served with last year's number."""
        plan = plan_fixtures["plan"]
        older = plan.model_copy(update={"summary_opening": "X with 7+ years of experience"})
        newer = plan.model_copy(update={"summary_opening": "X with 8+ years of experience"})
        args = plan_fixtures["plan_key_args"]

        assert plan_key(older, **args) != plan_key(newer, **args)


class TestProfileSeparation:
    def test_two_profiles_share_no_cache_entries(self, plan_fixtures) -> None:
        """Catches a CV cache that ignores whose facts it was built from:
        one profile would be served another's stored PDF."""
        plan = plan_fixtures["plan"]
        other = plan.model_copy(update={"profile_version": "another-profile"})
        args = plan_fixtures["plan_key_args"]
        assert plan_key(plan, **args) != plan_key(other, **args)
