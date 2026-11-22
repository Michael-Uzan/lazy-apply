"""The render/measure/trim cycle, against a real renderer.

This is the first test in the project that exercises WeasyPrint end to end.
It is still offline and still needs no API key.
"""

from collections.abc import Sequence

import pytest

from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.compose.render.loop import render_to_fit
from lazyapply_core.compose.render.weasy import render_pdf
from lazyapply_core.domain import CvBullet, CvContent, CvEntry, Profile

LONG = (
    "A deliberately long placeholder bullet written to consume several lines "
    "of the page so that the trim loop has something real to remove, repeated "
    "until the document cannot possibly fit on a single A4 page. "
) * 3


@pytest.fixture
def profile() -> Profile:
    return Profile(
        name="Jane Doe",
        headline="Full-Stack Engineer",
        location="Tel Aviv",
        email="jane@example.com",
        phone="052-5555555",
    )


def overstuffed(n: int, ranks: Sequence[int] | None = None) -> CvContent:
    """``n`` bullets, ranked ``0..n-1`` by default -- i.e. rank equals
    document position. That default is fine for "does the loop trim at
    all," but it can't tell a rank-driven drop from a position-driven one;
    pass ``ranks`` explicitly (see ``TestTrims.test_rank_not_position...``)
    whenever the point of the test is which bullets survive."""
    values = ranks if ranks is not None else range(n)
    return CvContent(
        summary="A summary.",
        experience=(
            CvEntry(
                label="Northwind Trading",
                period="2022–present",
                detail="Senior Full-Stack Engineer",
                bullets=tuple(CvBullet(text=LONG, rank=r) for r in values),
            ),
        ),
    )


class TestFits:
    def test_content_that_already_fits_is_not_trimmed(self, profile) -> None:
        content = CvContent(
            summary="A summary.",
            experience=(
                CvEntry(
                    label="Northwind Trading",
                    period="2022–present",
                    detail="Senior Full-Stack Engineer",
                    bullets=(CvBullet(text="Shipped the dashboard.", rank=0),),
                ),
            ),
        )
        result = render_to_fit(profile, content)
        assert result.trims == 0
        assert result.rendered.page_count == 1


class TestTrims:
    def test_an_overstuffed_cv_is_trimmed_down_to_one_page(self, profile) -> None:
        result = render_to_fit(profile, overstuffed(6))
        assert result.rendered.page_count == 1
        assert result.trims > 0

    def test_the_lowest_ranked_bullets_are_the_ones_removed(self, profile) -> None:
        result = render_to_fit(profile, overstuffed(6))
        ranks = [b.rank for b in result.content.all_bullets]
        assert ranks == sorted(ranks)
        assert ranks[0] == 0

    def test_rank_not_position_decides_what_survives(self, profile) -> None:
        """``overstuffed()``'s default ranks equal document position, so a
        drop-the-last-bullet implementation would pass the test above
        unchanged -- rank and position point the same way there. Shuffling
        the ranks breaks that tie: the lowest three values (0, 1, 2) sit at
        positions 6, 7, 4, not at the end, so only an implementation that
        actually reads ``rank`` keeps them."""
        shuffled = overstuffed(8, ranks=[3, 4, 6, 7, 2, 5, 0, 1])
        result = render_to_fit(profile, shuffled)
        surviving = sorted(b.rank for b in result.content.all_bullets)
        assert surviving == [0, 1, 2]

    def test_giving_up_reports_the_violation_rather_than_a_bad_pdf(self, profile) -> None:
        """Beyond the trim limit the result carries violations, so the caller
        fails loudly instead of shipping a two-page CV."""
        result = render_to_fit(profile, overstuffed(40))
        assert result.violations != ()

    def test_the_returned_render_describes_the_returned_content(self, profile) -> None:
        """A ``FitResult`` must not pair trimmed content with a pre-trim
        render.

        ``overstuffed(6)`` already exhausts ``TRIM_LIMIT`` on this machine --
        one surviving bullet is still over its own line budget, so the loop
        gives up rather than fits. The give-up path is the only place
        ``rendered`` and ``content`` can diverge, and a stale pairing still
        satisfies ``violations != ()``, so nothing else in this file would
        notice a regression here.
        """
        result = render_to_fit(profile, overstuffed(6))
        assert result.trims > 0 and result.violations != ()  # the give-up path, not a lucky fit

        again = render_pdf(assemble(profile, result.content))
        assert again.page_count == result.rendered.page_count
        assert len(again.boxes) == len(result.rendered.boxes)
