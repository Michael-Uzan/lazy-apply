"""Turning a FitReport into a SelectionPlan.

Pure code. No model, no network. This is where the CV's shape is decided.
"""

from lazyapply_core.compose.plan import build_plan, rank_for
from lazyapply_core.domain import MatchStatus, RequirementKind


class TestRanking:
    def test_must_have_strong_outranks_everything(self) -> None:
        assert rank_for(RequirementKind.MUST_HAVE, MatchStatus.STRONG) == 0

    def test_ranks_are_ordered_as_documented(self) -> None:
        ranks = [
            rank_for(RequirementKind.MUST_HAVE, MatchStatus.STRONG),
            rank_for(RequirementKind.MUST_HAVE, MatchStatus.PARTIAL),
            rank_for(RequirementKind.NICE_TO_HAVE, MatchStatus.STRONG),
            rank_for(RequirementKind.NICE_TO_HAVE, MatchStatus.PARTIAL),
        ]
        assert ranks == sorted(ranks)
        assert len(set(ranks)) == 4


class TestBuildPlan:
    def test_unmatched_requirements_are_excluded(self, fit_fixtures_weak) -> None:
        """A requirement the model scored NONE has no evidence to cite, so
        there is nothing honest to write about it.

        Asserted in three steps rather than one, so this fails loudly if
        ``medical_regulatory`` ever stops being in the fixture at all --
        otherwise the final assertion would pass vacuously for a role that
        simply never mentions it, proving nothing about exclusion.
        """
        role, report = fit_fixtures_weak["role"], fit_fixtures_weak["report"]
        assert "medical_regulatory" in {r.id for r in role.requirements}

        match = next(m for m in report.matches if m.requirement_id == "medical_regulatory")
        assert match.status is MatchStatus.NONE

        plan = build_plan(**fit_fixtures_weak)
        assert all(e.requirement_id != "medical_regulatory" for e in plan.entries)

    def test_entries_are_grouped_under_their_position(self, fit_fixtures_strong) -> None:
        plan = build_plan(**fit_fixtures_strong)
        assert {p.position_id for p in plan.positions} <= {
            "northwind-trading",
            "orchid-labs",
            "lazy-apply",
        }

    def test_a_position_with_no_matched_evidence_is_dropped(self, fit_fixtures_strong) -> None:
        """An employer heading with nothing under it is a dangling heading."""
        plan = build_plan(**fit_fixtures_strong)
        assert all(p.entries for p in plan.positions)

    def test_projects_keep_their_links(self, fit_fixtures_strong) -> None:
        plan = build_plan(**fit_fixtures_strong)
        projects = [p for p in plan.positions if p.links]
        assert projects
        assert all(link.label in {"Code", "App"} for p in projects for link in p.links)

    def test_role_and_profile_versions_are_recorded(self, fit_fixtures_strong) -> None:
        """Both key the cache. A plan that cannot say which profile it came
        from cannot be safely reused."""
        plan = build_plan(**fit_fixtures_strong)
        assert plan.role_id
        assert plan.profile_version
