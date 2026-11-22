"""Rendering HTML to a PDF, and measuring what came out.

These tests run offline -- WeasyPrint is a pure-Python renderer, no browser.
"""

from lazyapply_core.compose.render.weasy import assert_fonts_available, render_pdf

MINIMAL = """<!doctype html><html><head><style>
@page { size: A4; margin: 1in; }
body { font-family: Arial, sans-serif; font-size: 11pt; line-height: 1.15; }
</style></head><body>
<p data-budget="summary">One short line.</p>
<a href="https://example.com/repo">Code</a>
</body></html>"""

THREE_LINES = ("word " * 33).strip() + "."
"""Wraps to exactly three lines under MINIMAL's stylesheet on this machine:
50.60px measured -- the figure the brief's own bug report names. 50.60px is
37.95pt, not 50.60pt; a test that skipped the px->pt conversion would still
see this as 4 lines (37.95 / 12.65 happens to be exactly 3, so getting the
conversion WRONG and dividing 50.60 by LINE_PT would give ~4 -- that mismatch
is exactly bug B1."""


class TestRender:
    def test_produces_pdf_bytes(self) -> None:
        assert render_pdf(MINIMAL).pdf.startswith(b"%PDF-")

    def test_a_short_document_is_one_page(self) -> None:
        assert render_pdf(MINIMAL).page_count == 1

    def test_a_long_document_is_more_than_one_page(self) -> None:
        html = MINIMAL.replace(
            '<p data-budget="summary">One short line.</p>',
            "<p>Filler line.</p>" * 200,
        )
        assert render_pdf(html).page_count > 1


class TestMeasurement:
    def test_budgeted_boxes_are_measured(self) -> None:
        boxes = render_pdf(MINIMAL).boxes
        assert [box.budget for box in boxes] == ["summary"]

    def test_a_single_line_measures_about_one_line_high(self) -> None:
        from lazyapply_core.compose import layout

        box = render_pdf(MINIMAL).boxes[0]
        assert layout.lines_for(box.height_pt) == 1

    def test_a_genuinely_three_line_paragraph_measures_three_lines(self) -> None:
        """B1: box.height is CSS px (96/in), not pt (72/in). Measured on this
        machine, the three-line paragraph below renders to a 50.60px-tall
        BlockBox. Un-converted, 50.60 / LINE_PT (12.65) rounds to 4 lines --
        every multi-line budget would over-report by a third. Converted
        (50.60 * 0.75 = 37.95pt), it is exactly 3."""
        from lazyapply_core.compose import layout

        html = MINIMAL.replace(
            '<p data-budget="summary">One short line.</p>',
            f'<p data-budget="summary">{THREE_LINES}</p>',
        )
        box = render_pdf(html).boxes[0]
        assert layout.lines_for(box.height_pt) == 3

    def test_unmarked_elements_are_not_measured(self) -> None:
        html = MINIMAL.replace(' data-budget="summary"', "")
        assert render_pdf(html).boxes == ()


class TestFonts:
    def test_the_configured_font_resolves(self) -> None:
        """If Arial is absent, WeasyPrint substitutes silently and every
        line-height calculation in this package is wrong while the PDF still
        looks plausible. Fail loudly instead."""
        assert_fonts_available()
