"""Rendering HTML to a PDF, and measuring what came out.

These tests run offline -- WeasyPrint is a pure-Python renderer, no browser.
"""

import tomllib
from typing import Any

import pytest

from lazyapply_core.compose.render import weasy
from lazyapply_core.compose.render.weasy import assert_fonts_available, render_pdf
from lazyapply_core.config import REPO_ROOT

MINIMAL = """<!doctype html><html><head><style>
@page { size: A4; margin: 1in; }
body { font-family: Arial, sans-serif; font-size: 10pt; line-height: 1.15; }
</style></head><body>
<p data-budget="summary">One short line.</p>
<a href="https://example.com/repo">Code</a>
</body></html>"""

THREE_LINES = ("word " * 36).strip() + "."
"""Wraps to exactly three lines under MINIMAL's stylesheet on this machine:
50.60px measured at 11pt -- the figure the brief's own bug report names. 50.60px is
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


class TestRenderLock:
    def test_render_holds_the_lock(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Catches a render reached with no lock held. A revision and a queued
        job can render at once in the TUI, and WeasyPrint does not document
        itself as thread-safe; an unguarded call is a crash or a mis-measured
        page that only shows up under that race."""
        held: list[bool] = []
        real = weasy.HTML

        class Recording:
            def __init__(self, **kwargs: Any) -> None:
                self._inner = real(**kwargs)

            def render(self, **kwargs: Any) -> Any:
                held.append(weasy.RENDER_LOCK.locked())
                return self._inner.render(**kwargs)

        monkeypatch.setattr(weasy, "HTML", Recording)
        render_pdf(MINIMAL)
        assert_fonts_available()

        assert held
        assert all(held)


class TestFonts:
    def test_the_configured_font_resolves(self) -> None:
        """If Arial is absent, WeasyPrint substitutes silently and every
        line-height calculation in this package is wrong while the PDF still
        looks plausible. Fail loudly instead."""
        assert_fonts_available()


class TestBootstrapBlastRadius:
    """The DYLD relaunch is justified, but it must not escape this repository.

    ``weasy.py`` triggers ``import_weasyprint()`` at module import, from any
    context. Registering it as a ``pytest11`` entry point meant anyone who
    installed ``lazyapply-core`` got their *own* pytest process re-exec'd with
    a mutated environment, for a library they may never have imported. The
    early load is still needed -- pytest's output capturing swallows a
    relaunch triggered after conftest loading starts -- so it is arranged in
    this repo's own pytest config, which ships in no wheel.
    """

    def test_no_pytest_plugin_is_declared_in_the_package_metadata(self) -> None:
        declared = _pyproject()["project"].get("entry-points", {})
        assert "pytest11" not in declared

    def test_the_early_load_is_still_arranged_for_this_repo(self) -> None:
        """The other half, and not optional. Deleting the entry point without
        replacing it would satisfy the test above while quietly restoring the
        bug it was added for: a relaunch during collection inherits the
        capture manager's file descriptors, so a failing test's traceback
        vanishes."""
        addopts = _pyproject()["tool"]["pytest"]["ini_options"]["addopts"]
        assert "-p lazyapply_core.compose.render.weasy" in addopts


def _pyproject() -> dict[str, Any]:
    return tomllib.loads((REPO_ROOT / "core/pyproject.toml").read_text())
