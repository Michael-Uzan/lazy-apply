"""Page arithmetic derived from the CV template.

These numbers are transcribed from docs/cv-template/cv_template.docx. If the
template changes, these tests are the first thing that should fail.
"""

import pytest

from lazyapply_core.compose import layout


class TestConstants:
    def test_body_text_is_eleven_point_arial(self) -> None:
        assert layout.BODY_PT == 11.0
        assert layout.FONT_STACK.startswith("Arial")

    def test_line_height_matches_the_docx(self) -> None:
        """w:line=276 auto is 276/240 = 1.15."""
        assert layout.LINE_HEIGHT == 1.15

    def test_the_page_is_a4(self) -> None:
        """The stylesheet's @page size comes from here, not from CSS."""
        assert layout.PAGE == "A4"


class TestDerivedBudget:
    def test_one_body_line_is_twelve_point_six_five(self) -> None:
        assert round(layout.LINE_PT, 2) == 12.65

    def test_usable_height_excludes_both_margins(self) -> None:
        assert round(layout.USABLE_PT, 1) == 697.7

    def test_a_page_holds_fifty_five_body_lines(self) -> None:
        assert layout.MAX_LINES == 55


class TestLinesFor:
    def test_an_exact_single_line(self) -> None:
        assert layout.lines_for(layout.LINE_PT) == 1

    def test_rounds_to_the_nearest_whole_line(self) -> None:
        """Renderers return heights a hair off; 2.96 lines is three lines."""
        assert layout.lines_for(layout.LINE_PT * 2.96) == 3

    def test_zero_height_is_zero_lines(self) -> None:
        assert layout.lines_for(0.0) == 0

    def test_negative_height_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="negative"):
            layout.lines_for(-1.0)


class TestSectionBudget:
    def test_every_budgeted_section_is_named(self) -> None:
        assert set(layout.BUDGET) == {
            "summary",
            "bullet",
            "project_what",
            "project_how",
            "hobbies",
        }

    def test_experience_bullets_get_three_lines(self) -> None:
        """The system-design diagram says 3; the docx note says 2. 3 wins,
        and the page budget still leaves roughly eight lines of slack."""
        assert layout.BUDGET["bullet"] == 3
