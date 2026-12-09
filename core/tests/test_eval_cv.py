"""CV evaluation.

As in Phase 1, most metrics here are assertions rather than judgments: a
non-zero fact-violation count is a bug, not a score to improve. Everything
runs offline through the fake composer, so the suite measures the pipeline
rather than the model.
"""

from pathlib import Path
from typing import Any

import pytest

from conftest import NOW
from lazyapply_core.evals.cv import CvMetrics, evaluate_cv
from lazyapply_core.evals.golden import GoldenError, load_golden


class TestLabels:
    def test_cv_cases_load_from_the_golden_set(self) -> None:
        """Catches a loader that ignores the new section, which would make
        every CV metric silently measure nothing."""
        golden = load_golden()
        assert golden.cv_cases
        assert golden.cv_cases[0].expect_page_count == 1

    def test_an_unknown_field_in_a_cv_case_is_refused(self, tmp_path: Path) -> None:
        """The golden set is the one thing in this project that cannot be
        regenerated, so a typo must fail by name. Catches a permissive
        loader, where `expect_pages: 1` would silently default to
        something else."""
        path = tmp_path / "golden.yaml"
        path.write_text("version: 1\ncases: []\ncv_cases:\n  - role: r.txt\n    expect_pages: 1\n")

        with pytest.raises(GoldenError, match="expect_pages"):
            load_golden(path)

    def test_expected_coverage_is_exactly_the_must_haves_labelled_met(self) -> None:
        """Catches a CV label that drifts from the fit label it is derived
        from: a must-have labelled `none` listed here would demand a bullet
        no evidence can support, and a met one left out would let the CV drop
        it unnoticed."""
        from lazyapply_core.domain import MatchStatus

        golden = load_golden()
        fit = {case.role: case for case in golden.cases}
        for cv_case in golden.cv_cases:
            met = {r.id for r in fit[cv_case.role].requirements if r.status is not MatchStatus.NONE}
            assert cv_case.expect_covered <= met

    def test_a_cv_case_without_a_role_is_refused(self, tmp_path: Path) -> None:
        """Catches a loader that names the case "(unnamed)" and carries on,
        which would report a CV eval of nothing as a pass."""
        path = tmp_path / "golden.yaml"
        path.write_text("version: 1\ncases: []\ncv_cases:\n  - expect_page_count: 1\n")

        with pytest.raises(GoldenError, match="role"):
            load_golden(path)


class TestMetrics:
    def test_a_clean_run_reports_zero_fact_violations(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """The headline metric. Catches a metric wired to count something
        else -- a zero that means "nothing was checked" rather than "nothing
        was wrong"."""
        metrics = _run(content_fixtures, tmp_path)
        assert metrics.fact_violations == 0

    def test_a_corrupted_bullet_is_counted_as_a_fact_violation(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches a metric that is zero by construction: `compose_cv` raises
        on violations, so a count read from its result could never be
        anything else. The count has to come from running the verifiers
        itself, which is provable only by feeding it something wrong."""
        from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
        from lazyapply_core.evals.cv import count_fact_violations

        real = content_fixtures["bullets"]
        first = next(iter(real))
        broken = PositionBullets(
            bullets=[
                ComposedBullet(
                    requirement_id=b.requirement_id,
                    text=b.text + " It cut latency by 97%.",
                    evidence_ids=b.evidence_ids,
                )
                for b in real[first].bullets
            ]
        )
        count = count_fact_violations(
            {**real, first: broken},
            role=content_fixtures["role"],
            plan=content_fixtures["plan"],
            profile=content_fixtures["profile"],
            evidence=content_fixtures["by_id"],
        )
        assert count > 0

    def test_coverage_is_reported_against_the_labels(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """ "100% of met must-haves represented." Catches a metric that counts
        bullets, which would read as full coverage on a page that answers one
        requirement eight times."""
        metrics = _run(content_fixtures, tmp_path)
        assert metrics.expected_covered > 0
        assert metrics.covered == metrics.expected_covered

    def test_addressed_counts_requirements_that_own_a_bullet(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches `addressed` being an alias of `covered`. The page quota
        drops entries, so a bullet citing the dashboard block represents
        React, TypeScript and real-time work while only one of them owns the
        line: the two numbers must be able to differ."""
        metrics = _run(content_fixtures, tmp_path)
        assert 0 < metrics.addressed < metrics.covered

    def test_a_requirement_the_page_carries_no_evidence_for_is_not_covered(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches a coverage count that is just `len(expect_covered)`, which
        would pass whatever the page said."""
        from lazyapply_core.domain import Requirement, RequirementKind

        extra = Requirement(
            id="kubernetes",
            text="Runs production Kubernetes clusters.",
            kind=RequirementKind.MUST_HAVE,
            category=next(iter(content_fixtures["role"].requirements)).category,
        )
        role = content_fixtures["role"]
        fixtures = {
            **content_fixtures,
            "role": role.model_copy(update={"requirements": (*role.requirements, extra)}),
        }

        metrics = _run(fixtures, tmp_path, extra_expected=("kubernetes",))
        assert metrics.covered == metrics.expected_covered - 1

    def test_a_label_for_a_requirement_the_role_lacks_is_drift(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches a stale label read as a CV failure. With a canned
        extractor the ids differ from the labelled ones, and "1/8 covered"
        would send someone hunting the composer for a bug in the extractor."""
        from lazyapply_core.evals.runner import LabelDriftError

        with pytest.raises(LabelDriftError, match="not_a_requirement"):
            _run(content_fixtures, tmp_path, extra_expected=("not_a_requirement",))

    def test_the_page_count_is_measured_not_assumed(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches a hard-coded 1."""
        assert _run(content_fixtures, tmp_path).page_count == 1

    def test_the_first_run_hits_nothing_and_the_second_hits_everything(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """ "Cache hit rate on a second run: 100%." Catches a metric computed
        from one run, which can only ever report 0% -- and one that reads the
        cache after the run, which would report 100% on the cold run too."""
        cold = _run(content_fixtures, tmp_path)
        assert cold.cache_hits == 0
        assert cold.cache_total > 0

        warm = _run(content_fixtures, tmp_path)
        assert warm.cache_hits == warm.cache_total

    def test_a_reused_cv_is_still_fact_checked(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches a warm run that reports zero violations because the store
        short-circuited the verifiers, which would make the second run's
        headline number a statement about the cache rather than the CV."""
        _run(content_fixtures, tmp_path)
        warm = _run(content_fixtures, tmp_path)
        assert warm.covered == warm.expected_covered


def _run(
    fixtures: dict[str, Any], cache_root: Path, *, extra_expected: tuple[str, ...] = ()
) -> CvMetrics:
    """Evaluate the strong-match case offline against ``cache_root``."""
    from lazyapply_core.compose.cache import BulletCache
    from lazyapply_core.compose.fake import FakeComposer
    from lazyapply_core.compose.store import CvStore

    return evaluate_cv(
        report=fixtures["report"],
        role=fixtures["role"],
        profile=fixtures["profile"],
        evidence=fixtures["by_id"],
        expect_covered=(*_met_must_haves(fixtures), *extra_expected),
        composer=FakeComposer(),
        cache=BulletCache(cache_root / "bullets"),
        store=CvStore(cache_root / "cvs"),
        now=NOW,
    )


def _met_must_haves(fixtures: dict[str, Any]) -> tuple[str, ...]:
    """The must-haves the report cites evidence for -- what the golden label
    means by "strong or partial". Nice-to-haves are left out: the page quota
    may spend its lines elsewhere, and the eval asserts only what the verdict
    justifies."""
    from lazyapply_core.domain import RequirementKind

    must_haves = {
        r.id for r in fixtures["role"].requirements if r.kind is RequirementKind.MUST_HAVE
    }
    return tuple(
        m.requirement_id
        for m in fixtures["report"].matches
        if m.evidence_ids and m.requirement_id in must_haves
    )


class TestSummaryInTheEval:
    def test_the_warm_run_does_not_pick_the_title_again(
        self, content_fixtures: dict[str, Any], fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches an eval with no title cache: a warm run that is not free,
        and that can pick differently and miss the stored CV."""
        from lazyapply_core.compose.fake import FakeComposer
        from lazyapply_core.evals.cv import CvEvalInput, run_cv_evals
        from lazyapply_core.evals.golden import GoldenCvCase
        from lazyapply_core.telemetry import Run

        composer = FakeComposer()
        case = GoldenCvCase(role="r.txt", expect_covered=frozenset(), expect_page_count=1)
        item = CvEvalInput(
            case=case, role=content_fixtures["role"], report=content_fixtures["report"]
        )

        run_cv_evals(
            [item],
            profile=content_fixtures["profile"],
            evidence=content_fixtures["by_id"],
            composer_for=lambda run: composer,
            run_factory=lambda: Run.off("eval"),
            usage_log=tmp_path / "usage.jsonl",
            now=NOW,
        )

        assert composer.picks == 1

    def test_an_invented_span_in_the_summary_is_counted(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a fact metric that never reads the summary."""
        from lazyapply_core.evals.cv import count_fact_violations

        count = count_fact_violations(
            content_fixtures["bullets"],
            role=content_fixtures["role"],
            plan=content_fixtures["plan"],
            profile=content_fixtures["profile"],
            evidence=content_fixtures["by_id"],
            summary="across nine years.",
        )

        assert count == 1
