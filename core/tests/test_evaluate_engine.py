"""The fit pipeline end to end, with the model faked.

Three steps in order: the model judges, the verifier checks the grounding,
pure code computes the verdict. The ordering is the design -- an ungrounded
judgment must never reach the verdict, because a verdict is what the user
acts on.
"""

import pytest

from lazyapply_core.config import Thresholds
from lazyapply_core.domain import (
    Evidence,
    EvidencePack,
    MatchStatus,
    Profile,
    Requirement,
    RequirementCategory,
    RequirementEvidence,
    RequirementKind,
    Role,
    ScoredEvidence,
    Verdict,
)
from lazyapply_core.evaluate.base import EvaluationError
from lazyapply_core.evaluate.engine import evaluate_fit
from lazyapply_core.evaluate.fake import FakeEvaluator
from lazyapply_core.evaluate.schema import JudgedRequirement, Judgment
from lazyapply_core.evaluate.verifier import CitationError

THRESHOLDS = Thresholds()

PROFILE = Profile(
    profile_id="dana-levi",
    name="Dana Okonkwo",
    headline="Engineer",
    location="Lisbon",
    email="dana@example.com",
)


def evidence(slug: str) -> Evidence:
    return Evidence(
        evidence_id=f"ev_test__{slug}",
        title=slug,
        body="body",
        composed_text="body",
        content_hash="0" * 16,
        source_file="test.md",
    )


def requirement(rid: str, kind: RequirementKind = RequirementKind.MUST_HAVE) -> Requirement:
    return Requirement(id=rid, text=f"did {rid}", kind=kind, category=RequirementCategory.SKILL)


ROLE = Role(
    role_id="r1",
    title="Senior Engineer",
    raw_text="...",
    requirements=(requirement("a"), requirement("b")),
)

PACK = EvidencePack(
    role_id="r1",
    items=(
        RequirementEvidence(
            requirement=requirement("a"),
            hits=(ScoredEvidence(evidence=evidence("one"), score=0.56),),
        ),
        RequirementEvidence(requirement=requirement("b"), hits=()),
    ),
)


def judged(rid: str, status: MatchStatus, *ids: str) -> JudgedRequirement:
    return JudgedRequirement(
        requirement_id=rid, status=status, evidence_ids=list(ids), rationale=f"about {rid}"
    )


def run(*judgments: JudgedRequirement, thresholds: Thresholds = THRESHOLDS):  # type: ignore[no-untyped-def]
    return evaluate_fit(
        ROLE,
        PACK,
        PROFILE,
        evaluator=FakeEvaluator(Judgment(matches=list(judgments))),
        thresholds=thresholds,
        profile_version="pv1",
    )


class TestHappyPath:
    def test_produces_a_report_for_the_role(self) -> None:
        report = run(judged("a", MatchStatus.STRONG, "ev_test__one"), judged("b", MatchStatus.NONE))
        assert report.role_id == "r1"
        assert report.profile_version == "pv1"

    def test_the_verdict_is_computed_not_asked_for(self) -> None:
        """Nothing in the model's response names a verdict. Half the
        must-haves met is below the skip threshold."""
        report = run(judged("a", MatchStatus.STRONG, "ev_test__one"), judged("b", MatchStatus.NONE))
        assert report.must_have_coverage == 0.5
        assert report.verdict is Verdict.SKIP

    def test_a_fully_met_role_generates(self) -> None:
        report = run(
            judged("a", MatchStatus.STRONG, "ev_test__one"),
            judged("b", MatchStatus.STRONG, "ev_test__one"),
        )
        assert report.verdict is Verdict.GENERATE

    def test_citations_survive_into_the_report(self) -> None:
        """The report has to be auditable: a reader can look up every id."""
        report = run(judged("a", MatchStatus.STRONG, "ev_test__one"), judged("b", MatchStatus.NONE))
        assert report.matches[0].evidence_ids == ("ev_test__one",)

    def test_rationales_survive_into_the_report(self) -> None:
        report = run(judged("a", MatchStatus.STRONG, "ev_test__one"), judged("b", MatchStatus.NONE))
        assert report.matches[0].rationale == "about a"

    def test_the_retrieval_score_is_attached_from_the_pack(self) -> None:
        """Diagnostic for threshold tuning. It comes from retrieval, never
        from the model -- a model has no way to know a cosine distance."""
        report = run(judged("a", MatchStatus.STRONG, "ev_test__one"), judged("b", MatchStatus.NONE))
        assert report.matches[0].best_retrieval_score == pytest.approx(0.56)
        assert report.matches[1].best_retrieval_score is None

    def test_gaps_name_the_unmet_requirements(self) -> None:
        report = run(judged("a", MatchStatus.STRONG, "ev_test__one"), judged("b", MatchStatus.NONE))
        assert report.gaps == ("b",)

    def test_a_requirement_the_model_skipped_becomes_a_gap(self) -> None:
        report = run(judged("a", MatchStatus.STRONG, "ev_test__one"))
        assert report.gaps == ("b",)


class TestFailuresStopBeforeTheVerdict:
    def test_a_hallucinated_citation_raises(self) -> None:
        """An ungrounded judgment must never reach a verdict. The report would
        read convincingly, which is exactly the danger."""
        with pytest.raises(CitationError, match="ev_test__invented"):
            run(judged("a", MatchStatus.STRONG, "ev_test__invented"))

    def test_an_ungrounded_strong_raises(self) -> None:
        with pytest.raises(CitationError, match="no evidence"):
            run(judged("a", MatchStatus.STRONG))

    def test_a_provider_failure_propagates(self) -> None:
        failing = FakeEvaluator(Judgment(matches=[]), error=EvaluationError("rate limited"))
        with pytest.raises(EvaluationError, match="rate limited"):
            evaluate_fit(
                ROLE,
                PACK,
                PROFILE,
                evaluator=failing,
                thresholds=THRESHOLDS,
                profile_version="pv1",
            )


class TestOneCall:
    def test_the_whole_role_is_judged_in_a_single_request(self) -> None:
        """Per-requirement calls would multiply the cost of every check by ten
        for no gain -- the model sees all the evidence either way."""
        evaluator = FakeEvaluator(
            Judgment(matches=[judged("a", MatchStatus.STRONG, "ev_test__one")])
        )
        evaluate_fit(
            ROLE,
            PACK,
            PROFILE,
            evaluator=evaluator,
            thresholds=THRESHOLDS,
            profile_version="pv1",
        )
        assert evaluator.calls == 1


class TestRepeatedJudgments:
    """The matching model repeats an entry when every requirement scores the
    same way. A repeat saying the same thing is collapsed; a repeat saying
    something different stops the pipeline."""

    def test_a_repeat_saying_the_same_thing_still_produces_a_report(self) -> None:
        report = run(
            judged("a", MatchStatus.STRONG, "ev_test__one"),
            judged("a", MatchStatus.STRONG, "ev_test__one"),
            judged("b", MatchStatus.NONE),
        )
        assert report.verdict is Verdict.SKIP

    def test_the_first_of_a_collapsed_pair_reaches_the_report(self) -> None:
        """The rationale is the only field the two entries differ in, so it is
        the only thing that can tell "the engine used the verifier's collapsed
        judgment" apart from "the report builder deduplicated by last-wins"."""
        first = judged("a", MatchStatus.STRONG, "ev_test__one")
        report = run(
            first,
            first.model_copy(update={"rationale": "the repeat"}),
            judged("b", MatchStatus.NONE),
        )
        assert report.matches[0].rationale == "about a"

    def test_a_repeat_saying_something_different_raises(self) -> None:
        """Two answers for one requirement, and no basis to choose between
        them. A verdict built on a coin flip is worse than no verdict."""
        with pytest.raises(CitationError, match="judged twice"):
            run(
                judged("a", MatchStatus.STRONG, "ev_test__one"),
                judged("a", MatchStatus.NONE),
            )


class TestRetry:
    """One answer the verifier rejects is asked again, once."""

    UNKNOWN_ID = Judgment(matches=[judged("nice-to-have", MatchStatus.NONE)])
    GROUNDED = Judgment(
        matches=[judged("a", MatchStatus.STRONG, "ev_test__one"), judged("b", MatchStatus.NONE)]
    )

    def _run(self, evaluator: FakeEvaluator):  # type: ignore[no-untyped-def]
        return evaluate_fit(
            ROLE,
            PACK,
            PROFILE,
            evaluator=evaluator,
            thresholds=THRESHOLDS,
            profile_version="pv1",
        )

    def test_an_ungrounded_answer_followed_by_a_grounded_one_produces_a_report(self) -> None:
        """Catches the engine raising on the first rejected answer. The judge is
        not deterministic: an answer naming a requirement that was never asked
        is usually right on the next ask, and failing the command threw away
        the extraction and retrieval it had already paid for."""
        evaluator = FakeEvaluator(self.UNKNOWN_ID, self.GROUNDED)
        report = self._run(evaluator)
        assert [m.requirement_id for m in report.matches] == ["a", "b"]
        assert evaluator.calls == 2

    def test_two_ungrounded_answers_still_raise(self) -> None:
        """Catches a retry that swallows the second failure and reports on the
        first answer, or on nothing. An ungrounded judgment must never reach
        the verdict, however many times it was asked."""
        evaluator = FakeEvaluator(self.UNKNOWN_ID)
        with pytest.raises(CitationError, match="nice-to-have"):
            self._run(evaluator)
        assert evaluator.calls == 2

    def test_a_grounded_first_answer_is_not_asked_again(self) -> None:
        """Catches a retry that always fires, doubling the cost of every check."""
        evaluator = FakeEvaluator(self.GROUNDED, self.UNKNOWN_ID)
        self._run(evaluator)
        assert evaluator.calls == 1

    def test_a_provider_failure_is_not_retried(self) -> None:
        """Catches a retry around the whole call. The SDK has already retried a
        provider fault with backoff; asking again learns nothing new."""
        evaluator = FakeEvaluator(self.GROUNDED, error=EvaluationError("down"))
        with pytest.raises(EvaluationError):
            self._run(evaluator)
        assert evaluator.calls == 1
