"""The render/measure/trim cycle, against a real renderer.

This is the first test in the project that exercises WeasyPrint end to end.
It is still offline and still needs no API key.
"""

import pytest

from lazyapply_core.compose.render.loop import render_to_fit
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


def overstuffed(n: int) -> CvContent:
    return CvContent(
        summary="A summary.",
        experience=(
            CvEntry(
                label="Northwind Trading",
                period="2022–present",
                detail="Senior Full-Stack Engineer",
                bullets=tuple(CvBullet(text=LONG, rank=i) for i in range(n)),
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

    def test_giving_up_reports_the_violation_rather_than_a_bad_pdf(self, profile) -> None:
        """Beyond the trim limit the result carries violations, so the caller
        fails loudly instead of shipping a two-page CV."""
        result = render_to_fit(profile, overstuffed(40))
        assert result.violations != ()
