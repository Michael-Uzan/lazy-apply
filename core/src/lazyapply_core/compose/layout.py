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
BODY_PT = 10.0  # docx says w:sz=22 (11pt); 10pt fits more of the page
NAME_PT = 22.0  # docx says w:sz=50 (25pt), w:b, w:jc=center
CONTACT_PT = 10.0  # docx says w:sz=24 (12pt), no w:b, w:jc=center
SECTION_PT = 12.0  # docx says w:sz=26 (13pt), w:b + w:u=single

LINE_HEIGHT = 1.15
"""``docDefaults`` says ``w:line="276"`` -- 276/240 = 1.15.

The docx disagrees with itself here, and the disagreement cost a round trip
worth recording. ``docDefaults`` says 276, but every *paragraph* in the
placeholder document overrides it with ``w:line="240"`` -- single. Reading
only the default, then only the overrides, gives two different numbers with
an equally good argument behind each.

The tie is broken by the reference CV, which is the document this template
exists to reproduce and which is visibly set at 1.15. A placeholder file's
paragraph properties are an artefact of how someone typed it; the rendered
CV is the specification.
"""

BLOCK_SPACE_PT = 9.0
"""Space above a section heading, an entry head and the summary.

The docx says 10pt: ``w:before="200" w:after="200"`` twips, 200/20 = 10pt.
This is the one constant here that is *not* the transcribed value, and the
reason is measured rather than aesthetic. Michael's CV -- six employers, one
project, nine section-level blocks -- comes to 25 text lines of a page that
holds 55 at this spacing. At 10pt it overflows by a single line, and the trim
loop drops his weakest bullet to fit. At 9pt it fits untrimmed.

A 1pt difference is invisible; a dropped bullet is not. Note also what the
docx actually specifies: 10pt *before and after*, which Word collapses
between adjacent blocks and CSS does not. The stylesheet sets top margins
only, so 10pt here already means something different from 10pt there -- this
is a layout reproduced from a document, not a document rendered.

Whatever this value is, it is the single biggest visual difference between
the template and a stylesheet that sets only ``margin: 0``: the page reads as
a wall of text without it.
"""

BULLET_INDENT_IN = 0.5
"""``w:ind w:left="720"`` twips. Where a bullet's text starts."""

BULLET_HANG_IN = 0.25
"""``w:ind w:hanging="360"`` twips. How far the glyph hangs back into the
margin, so wrapped lines align under the first line's text rather than under
the bullet."""

BULLET_GLYPH = "●"
"""``numbering.xml`` lvlText for all three lists."""

LINK_COLOR = "#1155cc"
"""Hyperlinks are blue and underlined.

The template defines no ``Hyperlink`` character style, so Word falls back to
its own blue -- there is no number in the docx to transcribe. This is the
value the reference CV renders with, and the alternative shipped first
(``color: #000; text-decoration: none``) made every link on the page
invisible as a link, which is worse than picking a defensible blue.
"""

PAGE = "A4"  # pgSz 11909 x 16834 twips
MARGIN_IN = 1.0  # pgMar=1440 twips

# --- Derived ---------------------------------------------------------------
BULLET_MARKER_IN = BULLET_INDENT_IN - BULLET_HANG_IN
"""Where the bullet glyph sits: 0.25in, the text indent less the hang.

Derived here rather than in the stylesheet so that the template holds no
arithmetic of its own -- the same reason every other measurement lives in
this module.
"""

WORDS_PER_LINE = 12
"""How many average words fill one rendered line of body text.

Measured, not computed: ``test_weasy.py``'s ``THREE_LINES`` fixture is 36
words of "word " and renders as exactly three lines at this stylesheet's
width. Dividing gives 12. (It was 33 words and 11 at 11pt body; 10pt text
fits about a tenth more words across the same width.)

Its only readers are the word caps in ``prompts``. A prompt cannot ask for
lines -- the model cannot see the page -- so the one place the page's
geometry has to be restated in words is here, derived, rather than typed
into the prompt where it would drift the next time the stylesheet moves.
"""

LINE_PT = BODY_PT * LINE_HEIGHT
"""Height of one body line: 11.5pt."""

BUDGET: dict[str, int] = {
    "summary": 7,
    "bullet": 3,
    "project_what": 2,
    "project_how": 3,
    "hobbies": 1,
    "project_links": 1,
}
"""Per-element line budgets declared by the template itself.

Each name is matched to a rendered element by its ``data-budget`` attribute:
the summary and the hobbies line carry theirs in the template, and every
bullet carries the one ``compose.content`` assigned it -- ``bullet`` under
Experience, ``project_what`` then ``project_how`` under Projects.

``summary`` is what the page accepts, not what the model is asked for: the
prompt asks for four lines (``prompts.SUMMARY_TARGET_LINES``). It was 5, and a
real summary of 6 failed a CV that had a third of its page empty. On a full
page the extra lines cost a trimmed bullet instead.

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
