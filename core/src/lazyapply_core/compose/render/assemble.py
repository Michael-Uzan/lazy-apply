"""Profile + CvContent -> a complete HTML document.

Two rules hold here, and both exist because the next step is a PDF someone
sends to an employer:

- Autoescaping is on. A bullet is model output, and model output must never
  be able to inject markup into the document.
- Hard facts are read from ``profile`` and nothing else. ``CvContent`` has no
  field for a name, a date or a degree, so the template cannot render a
  generated one even by mistake.
"""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from lazyapply_core.compose import layout
from lazyapply_core.domain import CvContent, Profile

TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "templates"

_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(default=True, default_for_string=True),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _stylesheet() -> str:
    """Render the print stylesheet from the layout constants.

    The CSS never hard-codes a size. Every number comes from ``layout``, so a
    change to the template measurements moves the stylesheet and the trim
    loop's arithmetic together.
    """
    return _env.get_template("cv.css.j2").render(
        page=layout.PAGE,
        margin_in=layout.MARGIN_IN,
        font_stack=layout.FONT_STACK,
        body_pt=layout.BODY_PT,
        name_pt=layout.NAME_PT,
        contact_pt=layout.CONTACT_PT,
        section_pt=layout.SECTION_PT,
        line_height=layout.LINE_HEIGHT,
        line_pt=round(layout.LINE_PT, 2),
    )


def assemble(profile: Profile, content: CvContent) -> str:
    """Build the complete HTML document for one CV."""
    return _env.get_template("cv.html.j2").render(
        profile=profile,
        content=content,
        stylesheet=_stylesheet(),
    )
