"""Profile + CvContent -> a complete HTML document.

Two rules hold here, and both exist because the next step is a PDF someone
sends to an employer:

- Autoescaping is on. A bullet is model output, and model output must never
  be able to inject markup into the document.
- Hard facts come from ``profile``. Identity and education are structurally
  safe: ``CvContent`` has no field for a name, an email or a degree, so the
  template cannot render a generated one. Employer, dates and job title are
  hard facts too, but they reach the template as ``CvEntry`` fields on
  ``content``, copied verbatim from ``profile`` by whoever builds the
  CvContent. That is convention rather than structure, which is why the
  content verifier checks them against ``profile.json`` byte for byte.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from lazyapply_core.compose import layout
from lazyapply_core.domain import CvContent, Profile

TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "templates"

_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(default=True, default_for_string=True),
    trim_blocks=True,
    lstrip_blocks=True,
)


class ContactItem(NamedTuple):
    """One piece of the contact line, hyperlinked or not."""

    label: str
    url: str | None = None


def contact_items(profile: Profile) -> tuple[ContactItem, ...]:
    """The contact line's parts, with every empty field already removed.

    Deciding *how many* separators a line needs is not work for an inline
    Jinja expression, and the template proved it: it printed ``profile.phone``
    unconditionally, so a profile without one -- the default, since
    ``Profile.phone`` is ``""`` -- rendered a CV whose contact line opened with
    a stray "| ". Dropping the empties here lets the template join on
    ``loop.first``, which makes a leading, trailing or doubled separator
    unrepresentable rather than merely unlikely.

    ``location`` is deliberately absent. It was briefly added here, on the
    grounds that ``profile.json`` carried "Tel Aviv, Israel" and no page ever
    rendered it -- but the reference CV has no location line, and a field
    existing is not a reason to print it. It stays a hard fact: ``render_facts``
    still injects it into the matching prompt, where it answers questions
    about relocation and work eligibility.

    Email leads, because that is the line's job -- it is how someone replies.
    """
    fields = (profile.email, profile.phone)
    return (
        *(ContactItem(value) for value in fields if value),
        *(ContactItem(link.label, str(link.url)) for link in profile.links),
    )


def _year(value: str) -> str:
    """The year out of a ``YearMonth`` profile date, e.g. "2018-06" -> "2018".

    Education rendered ``graduated`` raw, so one page carried two date
    conventions from the same profile: "2018-06" under Education beside
    "2022 - present" under Experience. Years everywhere -- the month a degree
    was awarded is not something an employer reads, and ``period`` has no
    month to show for an open-ended job anyway.
    """
    return value[:4]


_env.filters["year"] = _year


def _stylesheet() -> Markup:
    """Render the print stylesheet from the layout constants.

    The CSS never hard-codes a size. Every number comes from ``layout``, so a
    change to the template measurements moves the stylesheet and the trim
    loop's arithmetic together.

    Returned as ``Markup`` so that interpolating it into ``<style>`` does not
    escape it. Autoescaping is on for the whole environment and must stay on
    -- a bullet is model output. But the stylesheet is not model output: it is
    rendered from module constants in ``layout``, and escaping it silently
    broke the page. ``content: "●  "`` became ``content: &#34;●  &#34;``,
    which WeasyPrint dropped as an invalid value and then failed to resync on,
    discarding the rest of the stylesheet with it. Nothing in the suite
    asserted on a declaration after that point, so the only symptom was a
    warning on stderr and a page that quietly lost its bullet glyphs.
    """
    return Markup(
        _env.get_template("cv.css.j2").render(
            page=layout.PAGE,
            margin_in=layout.MARGIN_IN,
            font_stack=layout.FONT_STACK,
            body_pt=layout.BODY_PT,
            name_pt=layout.NAME_PT,
            contact_pt=layout.CONTACT_PT,
            section_pt=layout.SECTION_PT,
            line_height=layout.LINE_HEIGHT,
            line_pt=round(layout.LINE_PT, 2),
            block_space_pt=layout.BLOCK_SPACE_PT,
            bullet_indent_in=layout.BULLET_INDENT_IN,
            bullet_hang_in=layout.BULLET_HANG_IN,
            bullet_marker_in=layout.BULLET_MARKER_IN,
            bullet_glyph=layout.BULLET_GLYPH,
            link_color=layout.LINK_COLOR,
        )
    )


def assemble(profile: Profile, content: CvContent) -> str:
    return _env.get_template("cv.html.j2").render(
        profile=profile,
        content=content,
        contact=contact_items(profile),
        stylesheet=_stylesheet(),
    )
