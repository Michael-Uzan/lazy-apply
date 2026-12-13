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

    def test_line_height_matches_the_reference_cv(self) -> None:
        """1.15, from ``docDefaults``' ``w:line="276"``.

        The docx disagrees with itself: every paragraph in the placeholder
        overrides the default with ``w:line="240"`` -- single. Both readings
        shipped at different points. The reference CV, which is the document
        this template exists to reproduce, is set at 1.15, and a rendered CV
        beats a placeholder's paragraph properties as a specification.
        """
        assert layout.LINE_HEIGHT == 1.15

    def test_the_page_is_a4(self) -> None:
        """The stylesheet's @page size comes from here, not from CSS."""
        assert layout.PAGE == "A4"


class TestDerivedBudget:
    def test_one_body_line_is_twelve_point_six_five(self) -> None:
        assert round(layout.LINE_PT, 2) == 12.65


class TestPublicSurface:
    def test_every_exported_constant_has_a_consumer(self) -> None:
        """A constant whose only reader is a test is not a transcription --
        it is a number nothing can be wrong about.

        ``MAX_LINES``, ``USABLE_PT`` and ``PAGE_WIDTH_IN`` were exactly that:
        asserted here, read nowhere. They were kept on the premise that the
        trim loop reasons about page capacity before rendering, which the
        shipped loop does not -- it renders, then asks the renderer. Each
        name below is read by ``cv.css.j2``, ``lines_for``,
        ``verify.layout``, ``prompts.SUMMARY_MAX_WORDS`` or
        ``assert_fonts_available``; pinning the set is what stops a decorative
        one from drifting back in.
        """
        assert {name for name in vars(layout) if name.isupper() and not name.startswith("_")} == {
            "FONT_STACK",
            "BODY_PT",
            "NAME_PT",
            "CONTACT_PT",
            "SECTION_PT",
            "LINE_HEIGHT",
            "BLOCK_SPACE_PT",
            "BULLET_INDENT_IN",
            "BULLET_HANG_IN",
            "BULLET_MARKER_IN",
            "BULLET_GLYPH",
            "LINK_COLOR",
            "PAGE",
            "MARGIN_IN",
            "WORDS_PER_LINE",
            "LINE_PT",
            "BUDGET",
        }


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
            "project_links",
            "hobbies",
        }

    def test_experience_bullets_get_three_lines(self) -> None:
        """The system-design diagram says 3; the docx note says 2. 3 wins,
        and the page budget still leaves roughly eight lines of slack."""
        assert layout.BUDGET["bullet"] == 3
