"""HTML -> PDF, plus the measurements the trim loop needs.

WeasyPrint is a pure-Python renderer: no browser, no node, no 300MB download,
and page count is a function call rather than a screenshot. That is what makes
the trim loop cheap enough to run in a cycle and the test suite cheap enough
to stay offline.

Box measurement walks ``page._page_box``. That attribute is private API. It is
used deliberately, because the alternative -- estimating line counts from
character counts -- is wrong for a proportional font like Arial, and a wrong
budget check is worse than a brittle one. ``test_weasy.py`` covers the walk, so
a WeasyPrint upgrade that changes the box tree fails the suite loudly instead
of silently mis-measuring a CV.
"""

from __future__ import annotations

import threading
from typing import Any

from lazyapply_core.compose import layout
from lazyapply_core.compose.render._dyld_bootstrap import import_weasyprint
from lazyapply_core.compose.render.measured import MeasuredBox, RenderedCv

__all__ = [
    "RENDER_LOCK",
    "FontUnavailableError",
    "MeasuredBox",
    "RenderedCv",
    "assert_fonts_available",
    "render_pdf",
]
"""``MeasuredBox`` and ``RenderedCv`` are re-exported rather than defined here:
see ``measured.py`` for why they moved, and ``__all__`` so a linter does not
read the re-export as an unused import."""

_BUDGET_ATTRIBUTE = "data-budget"

# See _dyld_bootstrap's docstring for why this indirection exists: on macOS,
# WeasyPrint's native libraries are not always loadable without relaunching
# the process once, and that relaunch has to happen before pytest's output
# capturing starts to avoid silently losing output.
HTML, FontConfiguration = import_weasyprint()

_PX_PER_IN = 96.0
"""CSS pixels per inch (the CSS spec's fixed reference pixel)."""

_PT_PER_IN = 72.0
"""Points per inch (typography's unit, and the unit every constant in
``layout`` is expressed in)."""

_PT_PER_PX = _PT_PER_IN / _PX_PER_IN
"""WeasyPrint box geometry (``box.height``, ``box.width``) is in CSS pixels,
not points, even though the stylesheet is written in ``pt``. Measured on this
machine with the brief's own CSS: a 3-line paragraph renders to a 50.60px
BlockBox, which is 37.95pt -- 3 lines at ``LINE_PT``. Left un-converted, the
same box reports 50.60 / LINE_PT ~= 4 lines, over-reporting by a third. A
single-line box (16.87px = 12.65pt) happens to round to 1 line either way,
which is exactly why this conversion is easy to ship broken and not notice."""


RENDER_LOCK = threading.Lock()
"""One process-wide lock around every WeasyPrint layout.

The TUI lets a revision run while the queue renders another job's CV (spec,
"A revision while the queue runs"), so two threads can reach WeasyPrint at
once. Its thread-safety is not documented, and a race would show up as a crash
or a mis-measured page that no test reproduces. Rendering takes well under a
second and model calls dominate, so serialising it costs nothing a user sees.
One lock, not one per caller, because the shared state is WeasyPrint's."""


class FontUnavailableError(RuntimeError):
    """The configured font is not installed on this machine."""


def render_pdf(html: str) -> RenderedCv:
    """Lay out and render one HTML document.

    Returns the PDF bytes, the page count, the height of every element
    carrying a ``data-budget`` attribute, and the URLs of every link.
    """
    with RENDER_LOCK:
        document = HTML(string=html).render(font_config=FontConfiguration())
        boxes: list[MeasuredBox] = []
        links: set[str] = set()
        for page in document.pages:
            boxes.extend(_measure(page))
            links.update(_links(page))
        rendered = RenderedCv(
            pdf=document.write_pdf() or b"",
            page_count=len(document.pages),
            boxes=tuple(boxes),
            links=frozenset(links),
        )

    return rendered


def _measure(page: Any) -> list[MeasuredBox]:
    """Collect every budgeted box on one laid-out page, once per element.

    WeasyPrint lays out one element as several boxes that all carry the same
    ``.element`` -- a BlockBox for the paragraph, then a LineBox and a TextBox
    per rendered line. Walking without deduping would report a 3-line ``<p>``
    as three (or more) separate ``MeasuredBox`` entries, each at a fraction of
    the real height. Only the first box seen for a given element is kept:
    ``_walk`` is pre-order (parent before children), so the first box is
    always the outermost BlockBox, whose height is the full element height.
    Identity (``id()``) is what dedups, not the element itself -- lxml nodes
    are not reliably hashable or comparable across the proxies WeasyPrint
    hands back.
    """
    found: list[MeasuredBox] = []
    seen_element_ids: set[int] = set()
    for box in _walk(page._page_box):
        element = getattr(box, "element", None)
        if element is None or id(element) in seen_element_ids:
            continue
        seen_element_ids.add(id(element))
        budget = element.get(_BUDGET_ATTRIBUTE)
        if budget is not None:
            found.append(MeasuredBox(budget=budget, height_pt=float(box.height) * _PT_PER_PX))
    return found


def _links(page: Any) -> set[str]:
    """Every ``href`` on the page, read straight off the element.

    No dedup needed here the way ``_measure`` needs one: a set already
    collapses the repeated boxes WeasyPrint emits for one anchor, since what
    is kept is the URL, not a height that a repeat would double-count.
    """
    found: set[str] = set()
    for box in _walk(page._page_box):
        element = getattr(box, "element", None)
        if element is None:
            continue
        href = element.get("href")
        if href:
            found.add(href)
    return found


def _walk(box: Any) -> list[Any]:
    """Flatten the box tree. WeasyPrint nests block boxes arbitrarily deep."""
    boxes = [box]
    for child in getattr(box, "children", ()):
        boxes.extend(_walk(child))
    return boxes


def assert_fonts_available() -> None:
    """Fail if the configured font family is not installed.

    A missing Arial does not raise -- WeasyPrint substitutes silently, the PDF
    still looks plausible, and every line-height calculation in this package
    is quietly wrong. Checking once at startup turns that into an error with a
    name.

    Both probes pin an explicit, metrically-distinct fallback (``monospace``)
    rather than comparing against a made-up family name alone. A bogus family
    with no fallback resolves through the system's generic default, which on
    this machine is Helvetica -- metrically identical to Arial, so the two
    probes would measure the same width whether or not Arial is actually
    installed, and this check would raise "Arial is not installed" on a
    machine where it plainly is.
    """
    family = layout.FONT_STACK.split(",")[0].strip()
    probe = _text_width(f'<span style="font-family: {family}, monospace">MMMMMMMMMM</span>')
    fallback = _text_width(
        '<span style="font-family: __no_such_font__, monospace">MMMMMMMMMM</span>'
    )

    if probe == fallback:
        raise FontUnavailableError(
            f"font {family!r} is not installed; WeasyPrint would substitute it "
            f"silently and every layout measurement in compose.layout would be wrong"
        )


def _text_width(span_html: str) -> float:
    with RENDER_LOCK:
        page = (
            HTML(string=f"<html><body>{span_html}</body></html>")
            .render(font_config=FontConfiguration())
            .pages[0]
        )
    widths = [float(box.width) for box in _walk(page._page_box) if getattr(box, "text", None)]
    return widths[0] if widths else 0.0
