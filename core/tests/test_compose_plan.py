"""Turning a FitReport into a SelectionPlan.

Pure code. No model, no network. This is where the CV's shape is decided.
"""

import pytest

from lazyapply_core.compose.plan import build_plan, rank_for
from lazyapply_core.domain import EvidenceKind, MatchStatus, Position, RequirementKind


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


class TestSummaryOpening:
    def test_the_plan_carries_the_opening_it_is_given(self, fit_fixtures_strong) -> None:
        """Catches a plan that drops the opening, which leaves it out of the
        cache key and off the page."""
        plan = build_plan(**fit_fixtures_strong, opening="X with 8+ years of experience")

        assert plan.summary_opening == "X with 8+ years of experience"
        assert build_plan(**fit_fixtures_strong).summary_opening == ""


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


class TestHardFactsComeFromTheProfile:
    """``label``, ``period``, ``detail`` and ``url`` are hard facts.

    They print on the CV as the employer's name, dates and job title, and
    ``docs/phase-2-design.md`` lists all four as verbatim from ``profile.json``.
    Evidence front matter is hand-written prose beside hand-written prose: it
    repeats the company and dates for the embedder's benefit, and nothing
    checks that repetition against the profile. Reading the plan's hard facts
    off it means slice 7's byte-identical check would be comparing the code's
    own output against a second, unverified copy.
    """

    def test_the_profile_wins_when_evidence_front_matter_drifts(self, fit_fixtures_strong) -> None:
        """Drift the evidence's spelling, dates and job title all at once.

        Every assertion here is needed to pin a different field. The shipped
        code already read ``detail`` and ``url`` from the profile, so a test
        of those alone proves nothing; ``label`` and ``period`` came from the
        evidence, and an implementation that fixed only one of them passes the
        other's assertion.
        """
        fixtures = dict(fit_fixtures_strong)
        fixtures["evidence"] = tuple(
            ev.model_copy(
                update={"company": "northwind trading", "role": "Junior Dev", "start": "2019-01"}
            )
            if ev.position_id == "northwind-trading"
            else ev
            for ev in fixtures["evidence"]
        )

        plan = build_plan(**fixtures)
        northwind = next(p for p in plan.positions if p.position_id == "northwind-trading")
        assert northwind.label == "Northwind Trading"
        assert northwind.detail == "Senior Full-Stack Engineer"
        assert northwind.period == "2022 - present"

    def test_a_project_still_takes_its_facts_from_the_evidence(self, fit_fixtures_strong) -> None:
        """A project has no ``Profile.position`` by design -- its name, dates
        and links live only in evidence front matter.

        Without this, "always prefer the profile" and "refuse anything the
        profile cannot confirm" look identical, and the second would delete
        the Projects section from every CV.
        """
        plan = build_plan(**fit_fixtures_strong)
        project = next(p for p in plan.positions if p.position_id == "lazy-apply")
        assert project.label == "Lazy Apply"
        assert project.period.startswith("2026")
        assert project.url is None

    def test_employment_with_no_profile_position_is_refused(self, fit_fixtures_strong) -> None:
        """Renaming an employer in ``profile.json`` without re-ingesting its
        evidence leaves the heading with no verifiable source for any of its
        four hard facts. Falling back to the front matter would print the
        stale name as though the profile had said it.
        """
        fixtures = dict(fit_fixtures_strong)
        profile = fixtures["profile"]
        fixtures["profile"] = profile.model_copy(
            update={
                "positions": tuple(
                    p.model_copy(update={"company": "Northwind Holdings"})
                    if p.company == "Northwind Trading"
                    else p
                    for p in profile.positions
                )
            }
        )

        with pytest.raises(ValueError, match="northwind-trading"):
            build_plan(**fixtures)

    def test_a_project_never_consults_the_profile_even_on_a_slug_collision(
        self, fit_fixtures_strong
    ) -> None:
        """ "A project has no ``Profile.position`` by design" has to be enforced
        by the branch order, not just documented.

        Checking ``position is not None`` before the kind lets a project whose
        name slugs to the same string as some company inherit that position's
        label, title, dates and url -- a wrong job title and a wrong URL on a
        project heading. ``"Lazy-Apply"`` and ``"Lazy Apply"`` both slug to
        ``lazy-apply``, so a single hyphen in profile.json is enough.

        Catches exactly that order: with the position branch first, this
        returns ``label='Lazy-Apply'``, ``detail='Chief Confuser'``,
        ``period='2010-2011'`` and the wrong url. Asserting only ``label``
        would not notice the url leak, and the url is the field that then
        shows up as a spurious LINK_MISMATCH -- the Projects block renders
        ``entry.links``, never ``entry.url``, so the expected set would carry
        a URL the page cannot emit.
        """
        fixtures = dict(fit_fixtures_strong)
        profile = fixtures["profile"]
        fixtures["profile"] = profile.model_copy(
            update={
                "positions": (
                    *profile.positions,
                    Position(
                        company="Lazy-Apply",
                        title="Chief Confuser",
                        start="2010-01",
                        end="2011-01",
                        url="https://wrong.example.com",
                    ),
                )
            }
        )

        plan = build_plan(**fixtures)
        project = next(p for p in plan.positions if p.position_id == "lazy-apply")
        assert project.kind is EvidenceKind.PROJECT
        assert project.label == "Lazy Apply"
        assert project.detail == "grounded RAG fit engine"  # its tagline, not "Chief Confuser"
        assert project.period.startswith("2026")
        assert project.url is None
        assert {link.label for link in project.links} == {"Code", "App"}


class TestProjectHeaderFacts:
    def _project(self, fit_fixtures_strong, **update):
        fixtures = dict(fit_fixtures_strong)
        fixtures["evidence"] = tuple(
            ev.model_copy(update=update) if ev.position_id == "lazy-apply" else ev
            for ev in fixtures["evidence"]
        )
        plan = build_plan(**fixtures)
        return next(p for p in plan.positions if p.position_id == "lazy-apply")

    def test_a_project_shows_its_year_alone(self, fit_fixtures_strong) -> None:
        """Catches printing "2026 - present" for a project that carries a
        year: the heading would claim a span the author never wrote."""
        project = self._project(fit_fixtures_strong, year="2024")
        assert project.period == "2024"

    def test_tagline_becomes_the_projects_detail(self, fit_fixtures_strong) -> None:
        """Catches the tagline being read from ``role``, which an employment
        block also uses for its job title."""
        project = self._project(fit_fixtures_strong, tagline="grounded RAG engine")
        assert project.detail == "grounded RAG engine"

    def test_ai_is_the_fixed_label_never_the_raw_value(self, fit_fixtures_strong) -> None:
        """Catches printing the enum value ("agentic") instead of its label."""
        from lazyapply_core.domain import AiKind

        assert self._project(fit_fixtures_strong, ai=AiKind.AGENTIC).ai == "Agentic AI"
        assert self._project(fit_fixtures_strong, ai=AiKind.NONE).ai == "No AI"

    def test_an_unlabelled_project_prints_no_ai_tag(self, fit_fixtures_strong) -> None:
        """Catches defaulting a missing ``ai:`` to "No AI", which would label a
        project nobody classified."""
        assert self._project(fit_fixtures_strong, ai=None).ai == ""
