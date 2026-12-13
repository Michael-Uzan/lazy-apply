"""Protecting the current job when the page's total ceiling cuts.

The ceiling cuts the weakest rank first. On a posting whose headline theme is
only a nice-to-have, that took the current employer's best lines while six
tutorial projects kept theirs, because those projects matched generic
must-haves.
"""

from lazyapply_core.compose.ceiling import MAX_MATCHED_PROJECTS
from lazyapply_core.compose.quota import apply_quota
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


def project(index: int) -> PositionPlan:
    return position(
        f"project{index}",
        entry(f"req_a{index}", f"ev_test__a{index}", rank=0),
        entry(f"req_b{index}", f"ev_test__b{index}", rank=0),
        period=f"20{10 + index}",
        kind=EvidenceKind.PROJECT,
    )


def crowded_page() -> tuple[PositionPlan, ...]:
    """A current job with one must-have and two nice-to-haves, an older job,
    and six projects each holding two must-have lines: 3 + 3 + 12 = 18."""
    current = position(
        "current",
        entry("must", "ev_test__m", rank=0),
        entry("nice_a", "ev_test__na", rank=2),
        entry("nice_b", "ev_test__nb", rank=2),
    )
    older = position(
        "older",
        entry("old_a", "ev_test__oa", rank=0),
        entry("old_b", "ev_test__ob", rank=2),
        entry("old_c", "ev_test__oc", rank=2),
        period="2018 - 2021",
    )
    return (current, older, *(project(index) for index in range(6)))


class TestNewestJobFloor:
    def test_the_current_job_keeps_three_lines_while_projects_are_cut(self) -> None:
        """Catches a ceiling that cuts by rank alone: the current job's two
        nice-to-haves outrank nothing, so they went first and left a role
        about AI agents with one line from the employer that did the AI work."""
        kept = counts(apply_quota(crowded_page()))

        assert kept["current"] == 3
        assert sum(kept.values()) <= 12

    def test_every_project_that_stays_keeps_one_line(self) -> None:
        """Catches a floor that is paid for by emptying projects instead of
        thinning them: the no-empty-heading rule must still hold."""
        kept = counts(apply_quota(crowded_page()))

        assert all(count >= 1 for count in kept.values())

    def test_the_floor_does_not_invent_lines_the_job_never_had(self) -> None:
        """Catches a floor that pads: a current job with one matched line
        stays at one."""
        page = (
            position("current", entry("only", "ev_test__only", rank=3)),
            *(project(index) for index in range(7)),
        )

        assert counts(apply_quota(page))["current"] == 1

    def test_only_the_newest_job_is_protected(self) -> None:
        """Catches a floor applied to every job, which would stop the ceiling
        ever binding on a CV of long-tenured jobs. Two more jobs push the page
        over the ceiling now that only two projects are kept."""
        extra = tuple(
            position(
                f"job{index}",
                entry(f"r{index}a", f"ev_test__r{index}a"),
                entry(f"r{index}b", f"ev_test__r{index}b"),
                period=f"20{10 + index} - 20{12 + index}",
            )
            for index in range(2)
        )
        kept = counts(apply_quota((*crowded_page(), *extra)))

        assert kept["older"] < 3

    def test_a_project_is_never_the_protected_position(self) -> None:
        """Catches picking the newest by period across both sections: a 2026
        project would then take the protection a job should have."""
        page = (
            position("current", entry("a", "ev_test__a", rank=0), entry("b", "ev_test__b", rank=2)),
            *(project(index) for index in range(7)),
            position(
                "newest_project",
                entry("p", "ev_test__p", rank=0),
                entry("q", "ev_test__q", rank=0),
                period="2026",
                kind=EvidenceKind.PROJECT,
            ),
        )

        assert counts(apply_quota(page))["current"] == 2


def projects_of(positions: tuple[PositionPlan, ...]) -> list[str]:
    return [p.position_id for p in positions if p.kind is EvidenceKind.PROJECT]


class TestProjectCap:
    def test_six_matched_projects_are_cut_to_two(self) -> None:
        """Catches no cap at all: six one-line-each tutorial projects then
        take the room a current job's depth needed, and every project's
        must-have is protected from the trim loop by the coverage rule."""
        kept = apply_quota((position("current", entry("a", "ev_test__a")), *map(project, range(6))))

        assert len(projects_of(kept)) == MAX_MATCHED_PROJECTS == 2

    def test_the_best_ranked_projects_stay_and_age_breaks_a_tie(self) -> None:
        """Catches keeping the first two in file order, or the newest two
        whatever they matched: rank decides first, then the newer year."""
        weak = position(
            "weak",
            entry("w", "ev_test__w", rank=3),
            period="2026",
            kind=EvidenceKind.PROJECT,
        )
        strong_old = position(
            "strong_old", entry("s", "ev_test__s", rank=0), period="2019", kind=EvidenceKind.PROJECT
        )
        strong_new = position(
            "strong_new", entry("n", "ev_test__n", rank=0), period="2025", kind=EvidenceKind.PROJECT
        )
        strong_mid = position(
            "strong_mid", entry("m", "ev_test__m", rank=0), period="2022", kind=EvidenceKind.PROJECT
        )
        undated = position(
            "undated", entry("u", "ev_test__u", rank=0), period="", kind=EvidenceKind.PROJECT
        )
        kept = apply_quota((weak, undated, strong_old, strong_new, strong_mid))

        assert set(projects_of(kept)) == {"strong_new", "strong_mid"}

    def test_a_short_list_is_untouched(self) -> None:
        """Catches a cap that pads or reorders a short list."""
        page = (project(0), project(1))

        assert projects_of(apply_quota(page)) == ["project0", "project1"]
        assert projects_of(apply_quota(page[:1])) == ["project0"]

    def test_jobs_are_never_capped(self) -> None:
        """Catches a cap written over every position instead of projects."""
        jobs = tuple(
            position(
                f"job{index}", entry(f"r{index}", f"ev_test__j{index}"), period=f"20{10 + index}"
            )
            for index in range(5)
        )

        assert len(apply_quota(jobs)) == 5
