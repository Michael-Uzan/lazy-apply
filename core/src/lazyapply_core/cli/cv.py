"""`lazyapply cv` -- render the CV.

``--preview`` is the whole command until the composer exists: it renders the
template with the profile's real hard facts and placeholder prose, so the
layout can be judged before a single token is spent.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from lazyapply_core.cli._shared import DataDir, abort, settings_for
from lazyapply_core.compose.preview import placeholder_content
from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.compose.render.weasy import (
    FontUnavailableError,
    assert_fonts_available,
    render_pdf,
)
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.profile import load_profile

Out = Annotated[Path, typer.Option("--out", help="Where to write the PDF.")]
Preview = Annotated[
    bool,
    typer.Option("--preview", help="Render placeholder prose instead of calling a model."),
]


def cv(
    out: Out = Path("cv.pdf"),
    preview: Preview = False,
    data_dir: DataDir = None,
) -> None:
    """Render a CV to PDF."""
    if not preview:
        raise abort("only --preview is implemented so far (the composer arrives in slice 6)")

    settings = settings_for(data_dir)

    # A missing or malformed profile.json, or a font the machine doesn't have,
    # is a mistake for the user to fix -- not a crash to debug. Same stance as
    # fit.py: name the problem and stop, no traceback.
    try:
        profile = load_profile(settings.profile_path)
        assert_fonts_available()
        rendered = render_pdf(assemble(profile, placeholder_content(profile)))
    except (ParseError, FontUnavailableError, ValueError) as exc:
        raise abort(str(exc)) from exc

    out.write_bytes(rendered.pdf)

    pages = rendered.page_count
    typer.echo(f"wrote {out}  ({pages} page{'s' if pages != 1 else ''})")
