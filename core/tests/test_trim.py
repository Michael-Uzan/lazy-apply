"""Dropping ranked content until a CV fits.

The model is never asked to be shorter. It writes more than will fit, each
bullet carries the rank its requirement earned in the FitReport, and code
removes from the bottom. Deterministic, free, and it keeps exactly the
content that justifies the verdict.
"""

from lazyapply_core.compose.render.trim import TRIM_LIMIT, trim_once
from lazyapply_core.domain import CvBullet, CvContent, CvEntry


def entry(label: str, *ranks: int) -> CvEntry:
    return CvEntry(
        label=label,
        period="2022 - present",
        detail="Engineer",
        bullets=tuple(CvBullet(text=f"{label} bullet {r}", rank=r) for r in ranks),
    )


def content(*entries: CvEntry) -> CvContent:
    return CvContent(summary="A summary.", experience=entries, projects=())


class TestDropOrder:
    def test_drops_the_highest_rank_first(self) -> None:
        trimmed = trim_once(content(entry("Northwind", 0, 2, 1)))
        assert [b.rank for b in trimmed.all_bullets] == [0, 1]

    def test_drops_across_entries_not_only_the_last(self) -> None:
        """Rank is global. The weakest bullet goes, wherever it lives."""
        trimmed = trim_once(content(entry("Northwind", 0, 3), entry("Orchid", 1)))
        assert [b.text for b in trimmed.all_bullets] == [
            "Northwind bullet 0",
            "Orchid bullet 1",
        ]

    def test_a_tie_drops_the_later_bullet(self) -> None:
        """Ties are broken by document order so trimming is deterministic."""
        trimmed = trim_once(content(entry("Northwind", 1), entry("Orchid", 1)))
        assert [b.text for b in trimmed.all_bullets] == ["Northwind bullet 1"]

    def test_a_value_equal_bullet_elsewhere_is_not_also_dropped(self) -> None:
        """Two bullets can be equal by value and still be different bullets.

        `_without` drops by identity for this reason: `!=` would remove every
        bullet that compares equal to the victim, silently deleting content
        from an entry the trim loop never chose.
        """
        duplicate_text = "Shared duplicate bullet"
        first = CvBullet(text=duplicate_text, rank=9)
        second = CvBullet(text=duplicate_text, rank=9)
        cv = content(
            entry("Acme", 0),
            CvEntry(
                label="Northwind", period="2022 - present", detail="Engineer", bullets=(first,)
            ),
            CvEntry(label="Orchid", period="2022 - present", detail="Engineer", bullets=(second,)),
        )

        trimmed = trim_once(cv)

        assert [e.label for e in trimmed.experience] == ["Acme", "Northwind"]
        assert len(trimmed.all_bullets) == 2


class TestEmptying:
    def test_an_entry_with_no_bullets_left_is_removed(self) -> None:
        """An employer with no bullets is a dangling heading, not a CV entry."""
        trimmed = trim_once(content(entry("Northwind", 0), entry("Orchid", 1)))
        assert [e.label for e in trimmed.experience] == ["Northwind"]

    def test_returns_none_when_nothing_is_left_to_drop(self) -> None:
        assert trim_once(content()) is None

    def test_summary_is_never_trimmed(self) -> None:
        """The summary is the role-specific part. Losing it defeats the point."""
        trimmed = trim_once(content(entry("Northwind", 0)))
        assert trimmed is not None
        assert trimmed.summary == "A summary."


class TestLimit:
    def test_the_loop_is_bounded(self) -> None:
        """An unbounded trim loop would silently return a one-bullet CV."""
        assert TRIM_LIMIT == 5
