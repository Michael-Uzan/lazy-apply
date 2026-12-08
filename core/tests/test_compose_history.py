"""Every job stays on the page.

A CV built only from matched evidence left out three jobs of a real career, and
a reader sees that as five unexplained years.
"""

from typing import Any

from lazyapply_core.compose.brief import render_position
from lazyapply_core.compose.history import HISTORY_ID
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.domain import EvidenceKind


class TestEveryJob:
    def test_a_job_that_matched_nothing_is_still_planned(
        self, fit_fixtures_weak: dict[str, Any]
    ) -> None:
        """Catches a plan built from matches alone, which drops the job."""
        plan = build_plan(**fit_fixtures_weak)

        planned = {position.label for position in plan.positions}
        assert planned == {job.company for job in fit_fixtures_weak["profile"].positions}

    def test_its_one_line_is_written_from_its_own_evidence(
        self, fit_fixtures_weak: dict[str, Any]
    ) -> None:
        """Catches handing the filler line the whole catalogue, which would
        let one employer's work appear under another's name."""
        plan = build_plan(**fit_fixtures_weak)
        by_id = {block.evidence_id: block for block in fit_fixtures_weak["evidence"]}

        for position in plan.positions:
            (entry,) = position.entries
            assert entry.requirement_id == HISTORY_ID
            assert {by_id[i].position_id for i in entry.evidence_ids} == {position.position_id}

    def test_a_job_that_matched_gets_no_filler_line(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """Catches adding the line to every job, which spends page space
        saying a matched job a second time."""
        plan = build_plan(**fit_fixtures_strong)

        assert HISTORY_ID not in {entry.requirement_id for entry in plan.entries}

    def test_a_project_that_matched_nothing_stays_off(
        self, fit_fixtures_weak: dict[str, Any]
    ) -> None:
        """Catches treating projects as history. A missing project leaves no
        gap in anyone's career, so it earns its place by matching."""
        plan = build_plan(**fit_fixtures_weak)

        assert EvidenceKind.PROJECT not in {position.kind for position in plan.positions}

    def test_the_brief_says_what_to_write_instead_of_showing_a_bare_id(
        self, fit_fixtures_weak: dict[str, Any]
    ) -> None:
        """Catches the brief falling back to "work_history: work_history",
        which asks the model to answer a requirement that does not exist."""
        plan = build_plan(**fit_fixtures_weak)
        by_id = {block.evidence_id: block for block in fit_fixtures_weak["evidence"]}

        brief = render_position(plan.positions[0], evidence=by_id, role=fit_fixtures_weak["role"])

        assert f"{HISTORY_ID}: {HISTORY_ID}" not in brief
