"""The offline composer.

Not the design -- it writes by quoting evidence, which a real composer must
not do. It exists so the graph, the verifiers, the cache and the CLI can all
be exercised with no API key, which is the same reason ``evaluate.fake``
exists.
"""

from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.domain import (
    Evidence,
    EvidenceKind,
    PlanEntry,
    PositionPlan,
    Profile,
    Requirement,
    RequirementCategory,
    RequirementKind,
    Role,
)


def evidence(slug: str, body: str) -> Evidence:
    return Evidence(
        evidence_id=f"ev_test__{slug}",
        title=slug,
        body=body,
        composed_text=body,
        content_hash="0" * 16,
        source_file="test.md",
    )


def role_for(*ids: str) -> Role:
    return Role(
        role_id="r1",
        title="Engineer",
        company="Example",
        raw_text="posting",
        requirements=tuple(
            Requirement(
                id=rid,
                text=f"requirement {rid}",
                kind=RequirementKind.MUST_HAVE,
                category=RequirementCategory.SKILL,
            )
            for rid in ids
        ),
    )


PROFILE = Profile(
    profile_id="dana-levi",
    name="Dana Levi",
    headline="Senior Full-Stack Engineer",
    location="Tel Aviv, Israel",
    email="dana@example.com",
)

POSITION = PositionPlan(
    position_id="northwind",
    label="Northwind Trading",
    kind=EvidenceKind.EMPLOYMENT,
    detail="Senior Engineer",
    period="2022 - present",
    entries=(
        PlanEntry(requirement_id="react_production", evidence_ids=("ev_test__dashboard",), rank=0),
    ),
)

BY_ID = {
    "ev_test__dashboard": evidence(
        "dashboard", "Rebuilt the trading dashboard in React, cutting render time 40%."
    )
}


class TestPositions:
    def test_one_bullet_per_plan_entry(self) -> None:
        written = FakeComposer().write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        assert [b.requirement_id for b in written.bullets] == ["react_production"]

    def test_the_bullet_cites_the_evidence_the_plan_chose(self) -> None:
        """Catches a fake that cites nothing, which would make every offline
        run trip the citation check in slice 7 and hide a real bug in it."""
        written = FakeComposer().write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        assert written.bullets[0].evidence_ids == ["ev_test__dashboard"]

    def test_the_text_is_taken_from_the_cited_block(self) -> None:
        """The fake must stay grounded, or slice 7's number check fails on
        every offline run for reasons that have nothing to do with the
        verifier."""
        written = FakeComposer().write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        assert "trading dashboard" in written.bullets[0].text

    def test_no_duration_claim_survives_into_a_bullet(self) -> None:
        """Slice 7 forbids durations outright. Evidence prose legitimately
        contains them ("over three years"), so a fake that quoted blindly
        would fail its own verifier. Catches exactly that."""
        with_duration = {
            "ev_test__dashboard": evidence(
                "dashboard", "Spent 3 years rebuilding the dashboard in React."
            )
        }
        written = FakeComposer().write_position(
            POSITION, evidence=with_duration, profile=PROFILE, role=role_for("react_production")
        )
        assert "3 years" not in written.bullets[0].text

    def test_the_same_plan_produces_byte_identical_bullets(self) -> None:
        """Determinism is what lets a cache test prove a second run read the
        cache. Catches any randomness or dict-order dependence."""
        first = FakeComposer().write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        again = FakeComposer().write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        assert first == again

    def test_calls_are_counted(self) -> None:
        """Slice 8 proves a cached run makes zero calls. Without a counter
        that test can only assert the output, which a cache miss would also
        satisfy."""
        composer = FakeComposer()
        for _ in range(3):
            composer.write_position(
                POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
            )
        assert composer.positions == 3


class TestSummary:
    def test_the_summary_names_the_headline_from_the_profile(self) -> None:
        composer = FakeComposer()
        written = composer.write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        summary = composer.write_summary(
            tuple(written.bullets), role=role_for("react_production"), profile=PROFILE
        )
        assert PROFILE.headline in summary.text

    def test_after_an_opening_it_writes_a_continuation(self) -> None:
        """Catches a fake that repeats the headline code has already written,
        which would show twice on every offline page."""
        summary = FakeComposer().write_summary(
            (), role=role_for(), profile=PROFILE, opening="X with 8+ years of experience"
        )

        assert summary.text[0].islower()
        assert PROFILE.headline not in summary.text

    def test_summaries_are_counted_separately_from_positions(self) -> None:
        """One summary call per CV, however many positions. Catches a single
        shared counter, which would make slice 8's "zero model calls" claim
        unfalsifiable."""
        composer = FakeComposer()
        composer.write_summary((), role=role_for(), profile=PROFILE)
        assert (composer.positions, composer.summaries) == (0, 1)
