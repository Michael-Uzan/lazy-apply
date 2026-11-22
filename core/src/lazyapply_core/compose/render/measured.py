"""What a render produced, described without the thing that produced it.

These two types are the seam between rendering and verifying, and they live
apart from both for one reason: importing them must not require a renderer.
``verify/layout.py`` says every check in its package is pure code, and it used
to reach ``RenderedCv`` through ``weasy.py`` -- whose module body runs
``import_weasyprint()``, which on a machine without Pango either raises or
``os.execve``s the whole process. "Pure code" that cannot be imported without
native graphics libraries is not pure code, and a future server importing the
verifier would have relaunched itself to find out.

Nothing here imports WeasyPrint, pydantic or anything else in the package.
``weasy.py`` re-exports both names, so the import paths already in use keep
working.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MeasuredBox:
    """One laid-out element that declared a line budget."""

    budget: str
    height_pt: float


@dataclass(frozen=True)
class RenderedCv:
    pdf: bytes
    page_count: int
    boxes: tuple[MeasuredBox, ...]
    links: frozenset[str] = frozenset()
    """Every ``href`` found in the box tree, for the link-fidelity check in
    ``verify.layout``. Unlike ``boxes``, a link needs no dedup: a set already
    collapses the BlockBox/LineBox/TextBox repeats that ``_measure`` has to
    guard against, since the value being collected is the URL, not a height
    that would be wrong if counted twice."""
