"""Turning a FitReport into a SelectionPlan.

Pure code. No model, no network. This is where the CV's shape is decided.
"""

from lazyapply_core.compose.plan import build_plan, rank_for
from lazyapply_core.domain import MatchStatus, Position, RequirementKind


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
        """Every position that should appear does, with nothing extra.

        Equality, not subset: a subset check only proves no unexpected
        position shows up, never that the expected ones actually do -- an
        implementation that dropped every position would still pass it.
        """
        plan = build_plan(**fit_fixtures_strong)
        assert plan.positions
        assert {p.position_id for p in plan.positions} == {
            "northwind-trading",
            "orchid-labs",
            "lazy-apply",
        }

    def test_one_requirement_cited_from_two_positions_becomes_two_entries(
        self, fit_fixtures_strong
    ) -> None:
        """``architecture_ownership`` is cited from both Northwind (employment)
        and Lazy Apply (a project) in the fixture, precisely to catch a
        grouper that lumps a match's citations onto a single position --
        e.g. by keying on the first evidence id and ignoring the rest. That
        bug would still leave ``architecture_ownership`` in the plan, so the
        exclusion and grouping tests above would not notice; only counting
        the entries for this one requirement does.
        """
        plan = build_plan(**fit_fixtures_strong)
        owners = {
            p.position_id
            for p in plan.positions
            for e in p.entries
            if e.requirement_id == "architecture_ownership"
        }
        assert owners == {"northwind-trading", "lazy-apply"}

    def test_a_position_with_no_matched_evidence_is_dropped(self, fit_fixtures_strong) -> None:
        """An employer heading with nothing under it is a dangling heading.

        Asserts the plan is non-empty first: ``all()`` over an empty
        ``positions`` tuple is trivially True, so without this a regression
        that dropped every position (not just empty ones) would pass.
        """
        plan = build_plan(**fit_fixtures_strong)
        assert plan.positions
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

    def test_position_url_is_carried_from_the_profile(self, fit_fixtures_strong) -> None:
        """Regression guard, not a new behaviour: the code carries
        ``position.url`` into ``PositionPlan.url`` correctly today, and this
        pins it. The example profile's positions all have a ``None`` url, so
        without this test the carry has zero coverage -- an implementation
        that never read ``position.url`` at all would pass every other test
        in this file. The carry matters beyond tidiness: a later verifier
        checks that every profile URL appears in the rendered PDF, and a
        dropped url here would make that verifier blame the PDF for an
        omission that happened in the plan builder.
        """
        fixtures = dict(fit_fixtures_strong)
        profile = fixtures["profile"]
        northwind = next(p for p in profile.positions if p.company == "Northwind Trading")
        with_url = Position(
            company=northwind.company,
            title=northwind.title,
            start=northwind.start,
            end=northwind.end,
            url="https://example.com/northwind",
        )
        fixtures["profile"] = profile.model_copy(
            update={
                "positions": tuple(
                    with_url if p.company == "Northwind Trading" else p for p in profile.positions
                )
            }
        )

        plan = build_plan(**fixtures)
        northwind_plan = next(p for p in plan.positions if p.position_id == "northwind-trading")
        assert str(northwind_plan.url) == "https://example.com/northwind"
