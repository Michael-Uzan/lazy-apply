"""Layout verification: page count, line budgets, link fidelity.

Pure functions over a RenderedCv. No renderer is called here -- the inputs are
constructed directly, which is what keeps these tests instant.
"""

import subprocess
import sys
from pathlib import Path

import pytest

import lazyapply_core
from lazyapply_core.compose import layout
from lazyapply_core.compose.render.measured import MeasuredBox, RenderedCv
from lazyapply_core.compose.verify.layout import verify_layout
from lazyapply_core.domain import ViolationKind

SRC = Path(lazyapply_core.__file__).resolve().parents[1]

URLS = frozenset({"https://github.com/janedoe"})


def rendered(*, pages: int = 1, boxes: tuple[MeasuredBox, ...] = ()) -> RenderedCv:
    return RenderedCv(pdf=b"%PDF-1.7", page_count=pages, boxes=boxes)


def box(budget: str, lines: float) -> MeasuredBox:
    return MeasuredBox(budget=budget, height_pt=layout.LINE_PT * lines)


class TestPageCount:
    def test_one_page_is_clean(self) -> None:
        assert verify_layout(rendered(), URLS, found_urls=URLS) == ()

    def test_two_pages_is_a_violation(self) -> None:
        violations = verify_layout(rendered(pages=2), URLS, found_urls=URLS)
        assert [v.kind for v in violations] == [ViolationKind.PAGE_COUNT]
        assert "2 pages" in violations[0].detail


class TestLineBudgets:
    def test_a_summary_within_budget_is_clean(self) -> None:
        boxes = (box("summary", layout.BUDGET["summary"]),)
        assert verify_layout(rendered(boxes=boxes), URLS, found_urls=URLS) == ()

    def test_a_summary_over_budget_is_a_violation(self) -> None:
        boxes = (box("summary", layout.BUDGET["summary"] + 1),)
        violations = verify_layout(rendered(boxes=boxes), URLS, found_urls=URLS)
        assert [v.kind for v in violations] == [ViolationKind.LINE_BUDGET]
        assert "summary" in violations[0].detail

    def test_every_over_budget_box_is_reported(self) -> None:
        """Reporting only the first would make the trim loop iterate once per
        violation instead of fixing them together."""
        boxes = (box("bullet", 5), box("bullet", 6))
        violations = verify_layout(rendered(boxes=boxes), URLS, found_urls=URLS)
        assert len(violations) == 2

    def test_an_unknown_budget_name_is_rejected(self) -> None:
        """A typo in a template's data-budget attribute must not silently
        disable a check."""
        with pytest.raises(KeyError):
            verify_layout(rendered(boxes=(box("sumary", 1),)), URLS, found_urls=URLS)


class TestLinks:
    def test_a_missing_url_is_a_violation(self) -> None:
        violations = verify_layout(rendered(), URLS, found_urls=frozenset())
        assert [v.kind for v in violations] == [ViolationKind.LINK_MISMATCH]
        assert "github.com/janedoe" in violations[0].detail

    def test_an_unexpected_url_is_a_violation(self) -> None:
        extra = frozenset({*URLS, "https://evil.example.com"})
        violations = verify_layout(rendered(), URLS, found_urls=extra)
        assert [v.kind for v in violations] == [ViolationKind.LINK_MISMATCH]
        assert "evil.example.com" in violations[0].detail


class TestNoRendererNeeded:
    """``verify.layout``'s own docstring promises every check here is pure
    code. It was not importable without one.

    It reached ``RenderedCv`` through ``weasy.py``, whose module body runs
    ``import_weasyprint()`` -- which on a machine without Pango either raises
    or ``os.execve``s the process. So "pure code" could not be imported on a
    box with no native graphics libraries, and a future server importing the
    verifier would have triggered a process relaunch.
    """

    def test_the_checks_run_in_a_process_that_never_loads_weasyprint(self) -> None:
        """A subprocess, because ``sys.modules`` in this one is already
        polluted: ``test_weasy.py`` imports the renderer, and pytest's own
        bootstrap plugin imports it before collection even starts.

        Asserting on importability alone would pass a version that imports
        weasyprint and simply does not fail on this machine, which has Pango
        installed. Checking ``sys.modules`` is what makes the test mean
        "needs no renderer" rather than "happens to have one".
        """
        program = (
            "import sys\n"
            "from lazyapply_core.compose.verify.layout import verify_layout\n"
            "from lazyapply_core.compose.render.measured import MeasuredBox, RenderedCv\n"
            "assert 'weasyprint' not in sys.modules, sorted(sys.modules)[:5]\n"
            "rendered = RenderedCv(pdf=b'', page_count=2, boxes=(MeasuredBox('summary', 99.0),))\n"
            "assert len(verify_layout(rendered, frozenset(), found_urls=frozenset())) == 2\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", program],
            capture_output=True,
            text=True,
            env={"PYTHONPATH": str(SRC), "PATH": ""},
        )
        assert result.returncode == 0, result.stderr

    def test_the_renderer_still_re_exports_the_measurement_types(self) -> None:
        """``weasy.RenderedCv`` is the import path already in use elsewhere.
        Moving the definition must not break it, or this refactor trades one
        breakage for another."""
        from lazyapply_core.compose.render import weasy

        assert weasy.RenderedCv is RenderedCv
        assert weasy.MeasuredBox is MeasuredBox
