"""The renderer's input contract.

CvContent deliberately knows nothing about FitReport or Requirement. The
renderer takes a view-model; whoever builds that view-model owns the
tailoring decisions.
"""

import pytest

from lazyapply_core.domain import CvBullet, CvContent, CvEntry, Link


def entry(label: str, *bullets: tuple[str, int]) -> CvEntry:
    return CvEntry(
        label=label,
        url=None,
        period="2022 - present",
        detail="Senior Full-Stack Engineer",
        links=(),
        bullets=tuple(CvBullet(text=text, rank=rank) for text, rank in bullets),
    )


class TestCvBullet:
    def test_rank_zero_is_the_most_important(self) -> None:
        assert CvBullet(text="Shipped it.", rank=0).rank == 0

    def test_negative_rank_is_rejected(self) -> None:
        with pytest.raises(ValueError):
            CvBullet(text="Shipped it.", rank=-1)


class TestCvEntry:
    def test_a_project_entry_carries_links(self) -> None:
        project = CvEntry(
            label="Lazy Apply",
            url=None,
            period="2026",
            detail="",
            links=(Link(label="Code", url="https://example.com/repo"),),
            bullets=(CvBullet(text="Built a RAG pipeline.", rank=0),),
        )
        assert project.links[0].label == "Code"


class TestAllBullets:
    def test_collects_across_experience_and_projects(self) -> None:
        content = CvContent(
            summary="A summary.",
            experience=(entry("Northwind", ("a", 0), ("b", 2)),),
            projects=(entry("Lazy Apply", ("c", 1)),),
        )
        assert [b.text for b in content.all_bullets] == ["a", "b", "c"]

    def test_is_empty_when_there_are_no_entries(self) -> None:
        content = CvContent(summary="A summary.", experience=(), projects=())
        assert content.all_bullets == ()


class TestBulletBudget:
    """A bullet names the BUDGET entry that limits it.

    Before this, every bullet rendered ``data-budget="bullet"`` and the
    template's Projects section -- which the design budgets at two lines for
    *what* and three for *how* -- was checked against the three-line bullet
    budget instead.
    """

    def test_a_bullet_is_budgeted_as_a_bullet_by_default(self) -> None:
        """Catches a required field: every existing caller omits it."""
        assert CvBullet(text="Shipped it.", rank=0).budget == "bullet"

    def test_a_bullet_can_declare_another_budget(self) -> None:
        assert CvBullet(text="Shipped it.", rank=0, budget="project_what").budget == "project_what"


class TestProvenance:
    def test_a_bullet_carries_the_ids_it_was_written_from(self) -> None:
        """Catches a bullet that forgets its citations: a revision of one
        line needs the blocks it cites, and the page keeps only prose."""
        bullet = CvBullet(
            text="Shipped it.", rank=0, requirement_id="react", evidence_ids=("ev_a__b",)
        )

        assert (bullet.requirement_id, bullet.evidence_ids) == ("react", ("ev_a__b",))
