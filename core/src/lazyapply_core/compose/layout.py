"""Layout constants, transcribed from the CV template.

Source of truth: ``docs/cv-template/cv_template.docx``. No code reads that
file -- WeasyPrint cannot -- so its measurements are transcribed here once and
the stylesheet is rendered from these values.

Python owns the numbers rather than the CSS because the stylesheet is
generated from them: ``assemble._stylesheet`` renders ``cv.css.j2`` with these
values, and ``verify.layout`` checks measured boxes against ``BUDGET`` in the
same units. Two hand-maintained copies would drift, and the drift would be
invisible -- a budget check passing against a stylesheet that says something
else.

(It is *not* that the trim loop reasons about heights before rendering, which
this docstring used to claim: the shipped loop renders first and asks the
renderer for real boxes, because a character count says nothing about line
count in a proportional font.)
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

# --- Derived ---------------------------------------------------------------
LINE_PT = BODY_PT * LINE_HEIGHT
"""Height of one body line: 12.65pt."""

BUDGET: dict[str, int] = {
    "summary": 5,
    "bullet": 3,
    "project_what": 2,
    "project_how": 3,
    "hobbies": 1,
}
"""Per-element line budgets declared by the template itself.

Each name is matched to a rendered element by its ``data-budget`` attribute:
the summary and the hobbies line carry theirs in the template, and every
bullet carries the one ``compose.content`` assigned it -- ``bullet`` under
Experience, ``project_what`` then ``project_how`` under Projects.

``bullet`` is 3 rather than the docx's "no more than 2" note, matching the
system-design diagram. An A4 page less its 1in margins is 697.7pt, which is
55 body lines; three employers and one project at three-line bullets spend
roughly 47 of them (the derivation is in ``docs/phase-2-design.md``), so the
trim loop is a safety net rather than the primary mechanism.

That arithmetic is kept as prose rather than as ``USABLE_PT`` and
``MAX_LINES`` constants, which is what they were: nothing read them -- the
loop measures real boxes -- so their only reader was a test asserting the
number back, which cannot catch a mistake.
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
