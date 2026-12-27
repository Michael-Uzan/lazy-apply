"""Putting a revised line on a stored page, and refusing one that cites too wide.

The page here is the real strong-match CV, composed offline. Several of its
bullets share identical text, which is deliberate for these tests: the old
text-matching join in ``compose.nodes`` could not tell them apart, and a
revision must not repeat that mistake.
"""

from typing import Any

import pytest

from lazyapply_core.compose.revise.apply import (
    drop_bullet,
    drop_project,
    promote_project,
    replace_bullet,
    replace_summary,
)
from lazyapply_core.compose.revise.locate import link_position
from lazyapply_core.compose.revise.offered import verify_offered
from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.compose.verify.content import verify_content
from lazyapply_core.domain import CvBullet, CvEntry, Target, TargetKind, ViolationKind

NORTHWIND = "northwind-trading"
LAZY = "lazy-apply"


def bullet_target(position_id: str, index: int) -> Target:
    return Target(kind=TargetKind.BULLET, position_id=position_id, index=index)


def two_line_project(fixtures: dict[str, Any]) -> Any:
    """The page with a second line under the project, budgeted as a *how*."""
    content = fixtures["content"]
    project = content.projects[0]
    how = CvBullet(
        text="Built the tests.",
        rank=2,
        budget="project_how",
        requirement_id="x",
        evidence_ids=project.bullets[0].evidence_ids,
    )
    wider = project.model_copy(update={"bullets": (*project.bullets, how)})

    return content.model_copy(update={"projects": (wider,)})


class TestReplaceBullet:
    def test_only_words_and_citations_change(self, content_fixtures: dict[str, Any]) -> None:
        """Catches a replace that rebuilds the bullet from the model's answer.
        Rank decides what the trim loop drops and budget decides how tall the
        line may be; neither is the model's to set."""
        content = content_fixtures["content"]
        before = content.experience[0].bullets[2]

        after = (
            replace_bullet(
                content,
                content_fixtures["by_id"],
                bullet_target(NORTHWIND, 2),
                text="New words.",
                evidence_ids=("ev_northwind__real-time-trading-dashboard",),
            )
            .experience[0]
            .bullets[2]
        )

        assert after.text == "New words."
        assert after.evidence_ids == ("ev_northwind__real-time-trading-dashboard",)
        assert (after.rank, after.budget, after.requirement_id) == (
            before.rank,
            before.budget,
            before.requirement_id,
        )

    def test_a_line_is_found_by_place_not_by_text(self, content_fixtures: dict[str, Any]) -> None:
        """Catches the text-match join: three Northwind lines read the same,
        and replacing the second must leave the first and third alone."""
        content = content_fixtures["content"]
        lines = content.experience[0].bullets
        assert lines[0].text == lines[1].text == lines[4].text

        edited = (
            replace_bullet(
                content,
                content_fixtures["by_id"],
                bullet_target(NORTHWIND, 1),
                text="Only this one.",
                evidence_ids=lines[1].evidence_ids,
            )
            .experience[0]
            .bullets
        )

        assert [b.text for b in edited].count("Only this one.") == 1
        assert edited[0].text == lines[0].text
        assert edited[4].text == lines[4].text

    def test_a_place_past_the_end_is_an_error(self, content_fixtures: dict[str, Any]) -> None:
        """Catches an IndexError, or worse a silent no-op, for a target that
        names a line the page does not have."""
        with pytest.raises(ValueError, match="no line 99"):
            replace_bullet(
                content_fixtures["content"],
                content_fixtures["by_id"],
                bullet_target(NORTHWIND, 99),
                text="x",
                evidence_ids=("a",),
            )

    def test_a_position_not_on_the_page_is_an_error(self, content_fixtures: dict[str, Any]) -> None:
        """Catches a typo in a target quietly editing nothing."""
        with pytest.raises(ValueError, match="nowhere"):
            drop_bullet(
                content_fixtures["content"],
                content_fixtures["by_id"],
                bullet_target("nowhere", 0),
            )


class TestDrop:
    def test_dropping_one_of_identical_lines_drops_one(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a drop that filters by text and takes every twin."""
        content = content_fixtures["content"]

        after = drop_bullet(content, content_fixtures["by_id"], bullet_target(NORTHWIND, 1))

        assert len(after.experience[0].bullets) == len(content.experience[0].bullets) - 1

    def test_dropping_a_projects_first_line_makes_the_next_the_what(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches stale budgets. A project's first line is budgeted at two
        lines and the rest at three; leaving the old budgets on would print a
        *how* paragraph in the *what* slot and fail the layout check."""
        content = two_line_project(content_fixtures)
        assert [b.budget for b in content.projects[0].bullets] == ["project_what", "project_how"]

        after = drop_bullet(content, content_fixtures["by_id"], bullet_target(LAZY, 0))

        assert [b.budget for b in after.projects[0].bullets] == ["project_what"]
        assert after.projects[0].bullets[0].text == "Built the tests."

    def test_dropping_the_last_line_takes_the_heading_with_it(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a heading left with nothing under it, which is a formatting
        bug compose.content already refuses to produce."""
        content = content_fixtures["content"]
        assert len(content.projects[0].bullets) == 1

        after = drop_bullet(content, content_fixtures["by_id"], bullet_target(LAZY, 0))

        assert after.projects == ()
        assert after.experience == content.experience

    def test_dropping_a_project_touches_nothing_else(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a drop that removes by section and takes the jobs too."""
        content = content_fixtures["content"]

        after = drop_project(
            content,
            content_fixtures["by_id"],
            Target(kind=TargetKind.PROJECT, position_id=LAZY),
        )

        assert after.projects == ()
        assert after.experience == content.experience
        assert after.summary == content.summary


def test_replacing_the_summary_changes_only_the_summary(
    content_fixtures: dict[str, Any],
) -> None:
    """Catches a summary edit that rebuilds the page from the model's text."""
    content = content_fixtures["content"]

    after = replace_summary(content, "New summary.")

    assert after.summary == "New summary."
    assert after.experience == content.experience


def _on_the_link_line(content: Any, *, twice: bool = False) -> Any:
    """The page with its project reduced to a name on the link line."""
    project = content.projects[0]
    named = CvEntry(label=project.label, period="", detail="", links=project.links)
    more = (named, named) if twice else (named,)

    return content.model_copy(update={"projects": (), "more_projects": more})


class TestLinkLine:
    def test_a_link_line_project_is_found_by_its_label(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a lookup that reads the entry's bullets, as ``entry_position``
        does: a link-line entry has none, so it would name no position at all."""
        page = _on_the_link_line(content_fixtures["content"])

        assert link_position(page, content_fixtures["by_id"], LAZY) == 0

    def test_a_project_already_on_the_page_is_not_on_the_link_line(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a lookup that answers for any project, which would let
        PROMOTE run on a project that is already a full entry."""
        with pytest.raises(ValueError, match="link line"):
            link_position(content_fixtures["content"], content_fixtures["by_id"], LAZY)

    def test_two_link_entries_with_one_label_name_no_position(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a first-match lookup: a label is all a link entry carries,
        so two of them cannot be told apart and promoting either could promote
        the wrong project."""
        page = _on_the_link_line(content_fixtures["content"], twice=True)

        with pytest.raises(ValueError, match="more than one"):
            link_position(page, content_fixtures["by_id"], LAZY)


class TestPromoteProject:
    def test_moves_the_entry_and_nothing_else(self, content_fixtures: dict[str, Any]) -> None:
        """Catches a promote that rebuilds the page: the summary, the jobs and
        the header are not the move's to touch."""
        original = content_fixtures["content"]
        page = _on_the_link_line(original)

        after = promote_project(page, original.projects[0], label=original.projects[0].label)

        assert after.more_projects == ()
        assert after.projects == original.projects
        assert after.summary == original.summary
        assert after.experience == original.experience

    def test_the_new_entry_goes_last(self, content_fixtures: dict[str, Any]) -> None:
        """Catches an insert at the front, which would put an owner-chosen
        extra above the projects the plan ranked."""
        original = content_fixtures["content"]
        other = original.projects[0].model_copy(update={"label": "Other"})
        page = _on_the_link_line(original).model_copy(update={"projects": (other,)})

        after = promote_project(page, original.projects[0], label=original.projects[0].label)

        assert [entry.label for entry in after.projects] == ["Other", original.projects[0].label]


class TestOffered:
    def test_a_block_that_exists_but_was_not_shown_is_a_citation_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches trusting verify_content for this. It asks whether a block
        exists, so a revised Northwind line citing an Orchid story sails
        through it -- the specific failure a revision can add."""
        by_id = content_fixtures["by_id"]
        shown = (by_id["ev_northwind__real-time-trading-dashboard"],)
        wandering = ComposedBullet(
            requirement_id="react_production",
            evidence_ids=["ev_orchid__python-etl-for-clinical-data"],
            text="Built the ETL.",
        )

        found = verify_offered(wandering, offered=shown, position_id=NORTHWIND)
        passed = verify_content(
            {NORTHWIND: PositionBullets(bullets=[wandering])},
            role=content_fixtures["role"],
            plan=content_fixtures["plan"],
            profile=content_fixtures["profile"],
            evidence=by_id,
            vocabulary=frozenset(),
        )

        assert [v.kind for v in found] == [ViolationKind.CITATION]
        assert not [v for v in passed if v.kind is ViolationKind.CITATION]

    def test_citing_only_what_was_shown_passes(self, content_fixtures: dict[str, Any]) -> None:
        """Catches an over-strict check, which would refuse every revision."""
        by_id = content_fixtures["by_id"]
        block = by_id["ev_northwind__real-time-trading-dashboard"]
        fine = ComposedBullet(
            requirement_id="react_production", evidence_ids=[block.evidence_id], text="Built it."
        )

        assert verify_offered(fine, offered=(block,), position_id=NORTHWIND) == ()
