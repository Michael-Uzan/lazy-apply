"""Content verification: the grounding guarantee for the CV.

The matching step's verifier (Phase 1) answers "did the model cite a block
that exists". This one answers "does the prose say only what the cited blocks
say". A plausible ungrounded CV is worse than no CV, which is why every check
here is a hard failure rather than a warning.

Violations are returned, not raised: the graph repairs them. The repair cycle
is Task 25.
"""

from typing import Any

from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.compose.verify.content import verify_content
from lazyapply_core.domain import (
    CvContent,
    MatchStatus,
    RequirementKind,
    Violation,
    ViolationKind,
)


def bullets(position_id: str, *specs: tuple[str, list[str], str]) -> dict[str, PositionBullets]:
    return {
        position_id: PositionBullets(
            bullets=[
                ComposedBullet(requirement_id=rid, evidence_ids=ids, text=text)
                for rid, ids, text in specs
            ]
        )
    }


def run(
    fixtures: dict[str, Any],
    written: dict[str, PositionBullets],
    *,
    content: CvContent | None = None,
) -> tuple[Violation, ...]:
    """Verify ``written`` against the real strong-match plan.

    ``content`` defaults to None, which is the bullet-stage call: the page
    does not exist until the bridge has run, so the hard-fact check has
    nothing to read.
    """
    return verify_content(
        written,
        role=fixtures["role"],
        plan=fixtures["plan"],
        profile=fixtures["profile"],
        evidence=fixtures["by_id"],
        vocabulary=frozenset(),
        content=content,
    )


class TestCitations:
    def test_a_grounded_bullet_passes(self, content_fixtures: dict[str, Any]) -> None:
        """The fake composer quotes its cited block, so the real offline
        content must verify clean. A failure here means the verifier is
        wrong, not the fake."""
        violations = run(content_fixtures, content_fixtures["bullets"])

        assert [v for v in violations if v.kind is ViolationKind.CITATION] == []

    def test_an_invented_evidence_id_is_a_citation_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """The failure the whole design exists to prevent, in its CV form: a
        line that reads convincingly and cites nothing real."""
        position = content_fixtures["plan"].positions[0]
        entry = position.entries[0]
        written = bullets(
            position.position_id,
            (entry.requirement_id, ["ev_test__invented"], "Did a convincing thing."),
        )

        violations = run(content_fixtures, written)

        assert any(v.kind is ViolationKind.CITATION for v in violations)
        assert any("ev_test__invented" in v.detail for v in violations)

    def test_a_bullet_citing_nothing_is_a_citation_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a check that only validates the ids it is given, and so
        passes an empty list. An uncited line is not a weakly-cited one: every
        later check reads the cited blocks to do its work, so it would sail
        through the number and term checks too."""
        position = content_fixtures["plan"].positions[0]
        written = bullets(
            position.position_id, (position.entries[0].requirement_id, [], "Did a thing.")
        )

        violations = run(content_fixtures, written)

        assert any(v.kind is ViolationKind.CITATION for v in violations)

    def test_a_citation_violation_names_the_position_it_came_from(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """The repair cycle re-composes only the failing positions. Without
        this field it would have to re-compose all of them, which is the cost
        the per-position granularity exists to avoid."""
        position = content_fixtures["plan"].positions[0]
        written = bullets(
            position.position_id,
            (position.entries[0].requirement_id, ["ev_test__invented"], "x"),
        )

        cited = [v for v in run(content_fixtures, written) if v.kind is ViolationKind.CITATION]

        assert cited
        assert {v.position_id for v in cited} == {position.position_id}


class TestCoverage:
    def test_a_planned_must_have_with_no_bullet_is_a_coverage_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """The plan asked for a line and the composer did not write it, so
        the page is missing evidence the verdict rests on. Catches a verifier
        that only checks what *is* written and never what is missing."""
        position = content_fixtures["plan"].positions[0]
        kept = position.entries[0]
        written = bullets(
            position.position_id,
            (kept.requirement_id, list(kept.evidence_ids), "Did the thing."),
        )

        violations = run(content_fixtures, written)

        assert any(v.kind is ViolationKind.COVERAGE for v in violations)

    def test_after_trimming_a_must_have_is_needed_only_once(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches rechecking a trimmed page job by job, which failed a CV
        that showed Python under one heading because a second copy went."""
        plan = content_fixtures["plan"]
        first = plan.positions[0]
        again = first.model_copy(update={"position_id": "elsewhere"})
        doubled = plan.model_copy(update={"positions": (first, again)})
        written = bullets(
            first.position_id,
            *((e.requirement_id, list(e.evidence_ids), "Did it.") for e in first.entries),
        )
        after = verify_content(
            written,
            role=content_fixtures["role"],
            plan=doubled,
            profile=content_fixtures["profile"],
            evidence=content_fixtures["by_id"],
            vocabulary=frozenset(),
            trimmed=True,
        )

        assert not [v for v in after if v.kind is ViolationKind.COVERAGE]

    def test_after_trimming_a_must_have_shown_nowhere_still_fails(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a relaxed recheck that stopped checking altogether."""
        violations = verify_content(
            {},
            role=content_fixtures["role"],
            plan=content_fixtures["plan"],
            profile=content_fixtures["profile"],
            evidence=content_fixtures["by_id"],
            vocabulary=frozenset(),
            trimmed=True,
        )

        assert any(v.kind is ViolationKind.COVERAGE for v in violations)

    def test_an_unmet_must_have_needs_no_bullet(self, content_fixtures: dict[str, Any]) -> None:
        """A requirement scored NONE has nothing honest to write, so its
        absence from the page is correct rather than a gap.

        The strong fixture has no NONE match -- that is what makes it the
        strong fixture -- so one is made here by flipping a must-have and
        rebuilding the plan from the flipped report. ``build_plan`` excludes
        it, so the plan-driven check passes it silently; a report-driven
        check would demand a line citing evidence that no longer exists.
        """
        from lazyapply_core.compose.plan import build_plan

        role = content_fixtures["role"]
        report = content_fixtures["report"]
        must_have = next(
            m
            for m in report.matches
            if next(r for r in role.requirements if r.id == m.requirement_id).kind
            is RequirementKind.MUST_HAVE
        )
        unmet = report.model_copy(
            update={
                "matches": tuple(
                    m.model_copy(update={"status": MatchStatus.NONE, "evidence_ids": ()})
                    if m.requirement_id == must_have.requirement_id
                    else m
                    for m in report.matches
                )
            }
        )
        plan = build_plan(
            report=unmet,
            role=role,
            profile=content_fixtures["profile"],
            evidence=tuple(content_fixtures["by_id"].values()),
        )

        violations = verify_content(
            {},
            role=role,
            plan=plan,
            profile=content_fixtures["profile"],
            evidence=content_fixtures["by_id"],
            vocabulary=frozenset(),
        )

        assert not [
            v
            for v in violations
            if v.kind is ViolationKind.COVERAGE and must_have.requirement_id in v.detail
        ]

    def test_a_nice_to_have_needs_no_bullet(self, content_fixtures: dict[str, Any]) -> None:
        """Only must-haves justify the verdict. Catches a check that treats
        both kinds alike, which would fail every trimmed CV."""
        nice = {
            r.id
            for r in content_fixtures["role"].requirements
            if r.kind is RequirementKind.NICE_TO_HAVE
        }
        assert nice, "the fixture must contain at least one nice-to-have"

        violations = run(content_fixtures, {})

        assert not [
            v
            for v in violations
            if v.kind is ViolationKind.COVERAGE and any(rid in v.detail for rid in nice)
        ]

    def test_a_requirement_the_quota_dropped_is_not_a_coverage_failure(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Coverage is measured against the plan the composer was handed, not
        against the report.

        ``quota.apply_quota`` drops entries on purpose -- by rank, to fit the
        page -- so a met must-have can legitimately have no line. Driving
        coverage from the report would make every quota'd CV unverifiable,
        which is a verifier failing the design rather than the CV.
        """
        from lazyapply_core.compose.quota import apply_quota

        plan = content_fixtures["plan"]
        quotaed = plan.model_copy(update={"positions": apply_quota(plan.positions)})
        dropped = {entry.requirement_id for entry in plan.entries} - {
            entry.requirement_id for entry in quotaed.entries
        }
        assert dropped, "the fixture must have something for the quota to drop"

        written = {
            position.position_id: PositionBullets(
                bullets=[
                    ComposedBullet(
                        requirement_id=entry.requirement_id,
                        evidence_ids=list(entry.evidence_ids),
                        text="Did the thing.",
                    )
                    for entry in position.entries
                ]
            )
            for position in quotaed.positions
        }

        violations = verify_content(
            written,
            role=content_fixtures["role"],
            plan=quotaed,
            profile=content_fixtures["profile"],
            evidence=content_fixtures["by_id"],
            vocabulary=frozenset(),
        )

        assert [v for v in violations if v.kind is ViolationKind.COVERAGE] == []


class TestProseIsWired:
    """The orchestrator has to actually call the prose checks.

    Separate from ``test_verify_prose.py``, which tests them on hand-written
    lines. These two run the shipped offline content -- the fake composer
    quoting its own cited blocks, against a vocabulary built from the real
    pack -- which is the only place a shape filter that is too broad shows
    up before a paid run does it.
    """

    def test_the_real_offline_content_has_no_prose_violations(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """The fake quotes its evidence verbatim, so every number is
        supported and every term is claimed. A failure here is the term
        check's shape filter being too broad, not the fake being wrong."""
        from lazyapply_core.compose.vocab import build_vocabulary

        prose = {ViolationKind.NUMBER, ViolationKind.TERM, ViolationKind.DURATION}
        violations = verify_content(
            content_fixtures["bullets"],
            role=content_fixtures["role"],
            plan=content_fixtures["plan"],
            profile=content_fixtures["profile"],
            evidence=content_fixtures["by_id"],
            vocabulary=build_vocabulary(
                evidence=tuple(content_fixtures["by_id"].values()),
                profile=content_fixtures["profile"],
                role=content_fixtures["role"],
            ),
        )

        assert [v for v in violations if v.kind in prose] == []

    def test_an_adjusted_number_reaches_the_orchestrator(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches prose.py existing but never being called -- which every
        test in test_verify_prose.py would still pass."""
        position = content_fixtures["plan"].positions[0]
        entry = position.entries[0]
        written = bullets(
            position.position_id,
            (entry.requirement_id, list(entry.evidence_ids), "Cut triage 999,999%."),
        )

        violations = run(content_fixtures, written)

        assert any(v.kind is ViolationKind.NUMBER for v in violations)


class TestFactsAreWired:
    """The orchestrator has to actually call the hard-fact check.

    ``verify_content`` runs on the bullets, which exist before the bridge
    assembles a ``CvContent``; the facts check needs the assembled page. So
    ``content`` is optional, and these two tests are the only thing standing
    between "optional" and "never passed".
    """

    def test_a_tampered_employer_reaches_the_orchestrator(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches facts.py existing but never being called -- which every
        test in test_verify_facts.py would still pass."""
        content = content_fixtures["content"]
        tampered = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(update={"label": "Northwind Trading Ltd"}),
                    *content.experience[1:],
                )
            }
        )

        violations = run(content_fixtures, content_fixtures["bullets"], content=tampered)

        assert any(v.kind is ViolationKind.HARD_FACT for v in violations)

    def test_no_content_runs_no_hard_fact_check(self, content_fixtures: dict[str, Any]) -> None:
        """The bullet-stage call has no page to check yet. Catches a default
        that fabricates an empty CvContent, which would report every planned
        heading as missing from the page."""
        violations = run(content_fixtures, content_fixtures["bullets"])

        assert not [v for v in violations if v.kind is ViolationKind.HARD_FACT]
