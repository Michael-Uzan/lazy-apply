"""Layout constants, transcribed from the CV template.

Source of truth: ``docs/cv-template/cv_template.docx``. No code reads that
file -- WeasyPrint cannot -- so its measurements are transcribed here once and
the stylesheet is rendered from these values.

Python owns the numbers rather than the CSS because the trim loop has to
reason about line heights *before* a render happens. Two copies would drift,
and the drift would be invisible: a CV that fits on screen and overflows in
the PDF.
"""

from __future__ import annotations

# --- Transcribed from the document XML (w:sz is half-points) ---------------
FONT_STACK = "Arial, Helvetica, sans-serif"  # docDefaults/rPrDefault
BODY_PT = 11.0  # w:sz=22
NAME_PT = 25.0  # w:sz=50
CONTACT_PT = 12.0  # w:sz=24
SECTION_PT = 13.0  # w:sz=26
LINE_HEIGHT = 1.15  # w:line=276 auto -> 276/240

PAGE = "A4"  # pgSz 11909 x 16834 twips
MARGIN_IN = 1.0  # pgMar=1440 twips
PAGE_WIDTH_IN = 8.27  # pgSz w=11909 twips (A4)
PAGE_HEIGHT_IN = 11.69  # pgSz h=16834 twips (A4)

_POINTS_PER_INCH = 72.0

# --- Derived ---------------------------------------------------------------
LINE_PT = BODY_PT * LINE_HEIGHT
"""Height of one body line: 12.65pt."""

USABLE_PT = (PAGE_HEIGHT_IN - 2 * MARGIN_IN) * _POINTS_PER_INCH
"""Printable height once both margins are removed: 697.7pt."""

MAX_LINES = int(USABLE_PT // LINE_PT)
"""Body lines that fit on one page: 55."""

BUDGET: dict[str, int] = {
    "summary": 5,
    "bullet": 3,
    "project_what": 2,
    "project_how": 3,
    "hobbies": 1,
}
"""Per-element line budgets declared by the template itself.

``bullet`` is 3 rather than the docx's "no more than 2" note, matching the
system-design diagram. Three employers and one project then spend roughly 47
of the 55 available lines, so the trim loop is a safety net rather than the
primary mechanism.
"""


def lines_for(height_pt: float) -> int:
    """Convert a rendered box height into whole body lines.

    Rounds rather than truncates: a renderer returning 2.96 lines' worth of
    height has laid out three lines, and truncating would silently pass a
    budget the page has already broken.

    Raises:
        ValueError: on a negative height, which means the caller measured the
            wrong box rather than that the element is small.
    """
    if height_pt < 0:
        raise ValueError(f"negative box height: {height_pt}")
    return round(height_pt / LINE_PT)
