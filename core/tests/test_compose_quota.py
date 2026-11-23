"""How many bullets each position is allowed, and which ones lose.

Measured, not chosen. A six-job CV holds about twelve two-line bullets once
seven entry heads and their spacing are paid for, and the same page holds
sixteen when there are only two jobs -- so a flat per-position cap is wrong in
both directions. The taper in ``quota.py`` sums to what the page actually
takes at each shape; the numbers behind it are in that module's docstring.

Every rule here runs *before* the composer, which is the point. The trim loop
can already drop a bullet that does not fit, but it runs after the model has
been paid to write it. On this CV that was 12 bullets written for a page that
holds 7 -- 40% of the composition spend bought and discarded.
"""

import pytest

from lazyapply_core.compose.quota import PROJECT_BULLETS, apply_quota, limit_for
from lazyapply_core.domain import EvidenceKind, PlanEntry, PositionPlan


def entry(requirement_id: str, *evidence_ids: str, rank: int = 0) -> PlanEntry:
    return PlanEntry(requirement_id=requirement_id, evidence_ids=evidence_ids, rank=rank)


def position(
    position_id: str,
    *entries: PlanEntry,
    period: str = "2022 - present",
    kind: EvidenceKind = EvidenceKind.EMPLOYMENT,
) -> PositionPlan:
    return PositionPlan(
        position_id=position_id,
        label=position_id.title(),
        kind=kind,
        detail="Engineer",
        period=period,
        entries=entries,
    )


def counts(positions: tuple[PositionPlan, ...]) -> dict[str, int]:
    return {p.position_id: len(p.entries) for p in positions}


def many(n: int) -> tuple[PlanEntry, ...]:
    """``n`` entries, each citing its own block, ranked worst-last."""
    return tuple(entry(f"req{i}", f"ev_test__block{i}", rank=i) for i in range(n))


class TestLimitFor:
    @pytest.mark.parametrize(
        ("index", "expected"),
        [(0, 4), (1, 3), (2, 2), (3, 1), (4, 1), (9, 1)],
    )
    def test_the_taper_by_recency(self, index: int, expected: int) -> None:
        """The newest job earns the most lines and the oldest earns one.

        Catches a flat cap, which is what a reader notices: six bullets about
        a job from 2016 beside two about the current one reads as a CV
        written backwards.
        """
        assert limit_for(index, EvidenceKind.EMPLOYMENT) == expected

    def test_a_project_is_not_tapered(self) -> None:
        """A project's two lines are *what* it is and *how* it was built --
        ``BUDGET["project_what"]`` and ``project_how``, which exist because
        the layout names exactly those two. Catches a project inheriting the
        employment taper, where its position in time would decide whether it
        gets to say how it was built."""
        for index in (0, 3, 9):
            assert limit_for(index, EvidenceKind.PROJECT) == PROJECT_BULLETS


class TestTruncation:
    def test_the_newest_position_keeps_four(self) -> None:
        kept = apply_quota((position("northwind", *many(8)),))

        assert counts(kept) == {"northwind": 4}

    def test_the_weakest_entries_are_the_ones_dropped(self) -> None:
        """Rank, not document order: the weakest-ranked entry is the one that
        loses, even though it was appended first. Catches a truncation that
        keeps whatever the grouping loop happened to add first -- which is
        evidence-citation order, nothing to do with importance."""
        weak = entry("nice_to_have", "ev_test__a", rank=3)
        strong = entry("must_have", "ev_test__b", rank=0)
        others = tuple(entry(f"req{i}", f"ev_test__c{i}", rank=1) for i in range(3))

        kept = apply_quota((position("northwind", weak, strong, *others),))

        ids = [e.requirement_id for e in kept[0].entries]
        assert ids[0] == "must_have"
        assert "nice_to_have" not in ids

    def test_a_position_under_its_limit_is_untouched(self) -> None:
        kept = apply_quota((position("northwind", *many(2)),))

        assert counts(kept) == {"northwind": 2}

    def test_recency_comes_from_the_period_not_the_input_order(self) -> None:
        """Catches a quota that trusts argument order. ``build_plan`` builds
        positions from a dict keyed by position_id, so their order is the
        order evidence happened to be cited in -- nothing to do with time."""
        kept = apply_quota(
            (
                position("oldest", *many(8), period="2014 - 2016"),
                position("third", *many(8), period="2018 - 2020"),
                position("current", *many(8), period="2022 - present"),
                position("second", *many(8), period="2020 - 2022"),
            )
        )

        assert counts(kept) == {"current": 4, "second": 3, "third": 2, "oldest": 1}

    def test_a_six_job_cv_is_cut_to_what_the_page_holds(self) -> None:
        """The measured shape: 4+3+2+1+1+1 = 12, which renders one page.
        Catches a taper whose floor is 2, which gives 4+3+2+2+2+2 = 15 and
        two pages."""
        kept = apply_quota(
            tuple(
                position(f"job{i}", *many(8), period=f"20{20 - 2 * i:02d} - 20{22 - 2 * i:02d}")
                for i in range(6)
            )
        )

        assert sum(counts(kept).values()) == 12


class TestEvidenceDeduplication:
    def test_two_entries_citing_one_block_collapse_to_one(self) -> None:
        """The repetition the first real CV showed: six requirements selected
        the same dashboard story, so the page carried six restatements of it.
        Grounded every time, and still not a CV anyone would send."""
        kept = apply_quota(
            (
                position(
                    "northwind",
                    entry("react", "ev_test__dashboard", rank=0),
                    entry("typescript", "ev_test__dashboard", rank=1),
                ),
            )
        )

        assert [e.requirement_id for e in kept[0].entries] == ["react"]

    def test_the_better_ranked_requirement_keeps_the_block(self) -> None:
        kept = apply_quota(
            (
                position(
                    "northwind",
                    entry("nice", "ev_test__dashboard", rank=3),
                    entry("must", "ev_test__dashboard", rank=0),
                ),
            )
        )

        assert [e.requirement_id for e in kept[0].entries] == ["must"]

    def test_an_entry_citing_an_unused_block_as_well_survives(self) -> None:
        """Catches a dedupe keyed on "any id already seen", which would drop a
        bullet that has something new to say because it also draws on a block
        already written about."""
        kept = apply_quota(
            (
                position(
                    "northwind",
                    entry("react", "ev_test__dashboard", rank=0),
                    entry("graphql", "ev_test__dashboard", "ev_test__federation", rank=1),
                ),
            )
        )

        assert [e.requirement_id for e in kept[0].entries] == ["react", "graphql"]

    def test_the_same_block_under_two_positions_is_not_deduplicated(self) -> None:
        """Dedupe is per position. A block cited under two employers is
        already two bullets under two headings by design -- see
        ``plan._by_position``."""
        kept = apply_quota(
            (
                position("current", entry("react", "ev_test__shared"), period="2022 - present"),
                position("older", entry("react", "ev_test__shared"), period="2018 - 2020"),
            )
        )

        assert counts(kept) == {"current": 1, "older": 1}

    def test_deduplication_happens_before_truncation(self) -> None:
        """Order matters, and this is the test that pins it. Five entries on
        one block plus three on their own: dedupe first leaves 1 + 3 = 4 and
        the limit never bites; truncate first keeps five near-identical lines
        and then throws away the three that had something to add."""
        duplicates = tuple(entry(f"dup{i}", "ev_test__same", rank=i) for i in range(5))
        distinct = tuple(entry(f"own{i}", f"ev_test__own{i}", rank=5 + i) for i in range(3))

        kept = apply_quota((position("northwind", *duplicates, *distinct),))

        assert [e.requirement_id for e in kept[0].entries] == ["dup0", "own0", "own1", "own2"]
