"""The bar's texts and widths, without a widget."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from lazyapply_core.domain import Job, JobState, Mode
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.tabs.bar_look import (
    WIDE_FROM,
    Cell,
    bar_width,
    cell_markup,
    cells,
)
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.tabs.needs import Needs
from lazyapply_core.tui.theme import styled
from tui_fixtures import RecordingOpener, make_session

NARROW_ROOM = 76
"""An 80-column terminal inside the screens' own padding."""


@pytest.fixture
def session(tmp_path: Path) -> Session:
    return make_session(tmp_path, opener=RecordingOpener())


def job(*, company: str | None = None, title: str | None = None) -> Job:
    return Job(
        job_id="job",
        profile_id="dana-levi",
        mode=Mode.DEEP,
        state=JobState.READY,
        created_at="2026-12-28T10:00:00",
        company=company,
        title=title,
    )


def bar(
    session: Session, *, review: Job | None = None, unsaved: frozenset[Tab] = frozenset()
) -> dict[Tab, Cell]:
    drawn = cells(session, (), paused=False, review=review, unsaved=unsaved)

    return {cell.tab: cell for cell in drawn}


def text(cell: Cell, *, wide: bool) -> str:
    return styled(cell_markup(cell, open_tab=False, wide=wide)).plain


def test_info_comes_last_and_carries_no_mark(session: Session) -> None:
    """Catches Info drawn as a step: it is apart, on the right."""
    drawn = cells(session, (), paused=False, review=None, unsaved=frozenset())

    assert [cell.tab.number for cell in drawn] == [1, 2, 3, 4, 5, 0]
    assert (drawn[-1].text, drawn[-1].mark, drawn[-1].gray) == ("how it works", "", False)


def test_the_marks_follow_the_steps(session: Session) -> None:
    """Catches a mark that says finished while the step's rule says otherwise."""
    drawn = bar(replace(session, needs=Needs(voyage_key=False)))

    assert (drawn[Tab.SETTINGS].mark, drawn[Tab.SETTINGS].text) == ("missing", "no Voyage key")
    assert drawn[Tab.FACTS].mark == "ok"


def test_the_dashboard_is_gray_until_every_step_is_done(session: Session) -> None:
    """Catches a dashboard lit while pasting is still refused."""
    assert bar(replace(session, evidence={}))[Tab.DASHBOARD].gray
    assert not bar(session)[Tab.DASHBOARD].gray


@pytest.mark.parametrize(
    ("review", "shown"),
    [
        (job(company="Lumen Labs", title="Engineer"), "Lumen Labs"),
        (job(title="Engineer"), "Engineer"),
        (job(company="Consolidated Widgets International"), "Consolidated Widget…"),
        (job(company="Lumen\nLabs"), "Lumen Labs"),
    ],
)
def test_review_names_the_open_cv(session: Session, review: Job, shown: str) -> None:
    """Catches a long or two-line name pushing the bar past the width it was measured for."""
    drawn = bar(session, review=review)[Tab.REVIEW]

    assert (drawn.text, drawn.gray) == (shown, False)
    assert len(drawn.text) <= 20


def test_review_is_gray_with_no_cv(session: Session) -> None:
    """Catches an empty Review that looks like it holds something."""
    drawn = bar(session)[Tab.REVIEW]

    assert (drawn.text, drawn.gray) == ("no CV open", True)


def test_wide_is_two_lines_and_narrow_is_one(session: Session) -> None:
    """Catches the dot or the mark lost in one of the two forms."""
    cell = bar(session, unsaved=frozenset({Tab.EVIDENCE}))[Tab.EVIDENCE]
    count = len(session.evidence)

    assert text(cell, wide=True).splitlines() == [" 3 Evidence • ", f" ✓ {count} stories "]
    assert text(cell, wide=False) == "3 Evidence • ✓"


def test_a_cell_with_no_mark_has_no_gap_for_one(session: Session) -> None:
    """Catches a stray space where the mark of a step would be."""
    drawn = bar(session)

    assert text(drawn[Tab.DASHBOARD], wide=False) == "4 Dashboard"
    assert text(drawn[Tab.DASHBOARD], wide=True).splitlines()[1] == " no postings yet "


def test_the_open_tab_looks_different(session: Session) -> None:
    """Catches a bar on which nobody can tell where they are."""
    cell = bar(session)[Tab.FACTS]

    assert cell_markup(cell, open_tab=True, wide=True) != cell_markup(
        cell, open_tab=False, wide=True
    )


@pytest.mark.parametrize("wide", [True, False])
def test_a_company_name_is_printed_as_typed(session: Session, wide: bool) -> None:
    """Catches a posting's text read as markup: it could restyle the bar or close the app."""
    cell = bar(session, review=job(company="[b]x"))[Tab.REVIEW]

    assert cell.text == "[b]x"
    if wide:
        assert "[b]x" in text(cell, wide=True)


def widest() -> list[Cell]:
    """Every tab with the longest text it can hold, and both dots."""
    texts = {
        Tab.SETTINGS: ("no Anthropic key", "missing"),
        Tab.FACTS: ("99 jobs, 99 degrees", "ok"),
        Tab.EVIDENCE: ("saved, not in use yet", "missing"),
        Tab.DASHBOARD: ("1 running, 99 ready", ""),
        Tab.REVIEW: ("x" * 20, ""),
        Tab.INFO: ("how it works", ""),
    }
    dotted = {Tab.FACTS, Tab.EVIDENCE}

    return [
        Cell(tab, shown, mark, gray=False, unsaved=tab in dotted)  # type: ignore[arg-type]  # a test's literal
        for tab, (shown, mark) in texts.items()
    ]


def test_the_longest_texts_fit_where_the_wide_bar_begins() -> None:
    """Catches ``WIDE_FROM`` typed as a number and left behind when a text grows."""
    assert bar_width(widest(), wide=True) <= WIDE_FROM


def test_the_narrow_bar_fits_a_small_terminal() -> None:
    """Catches a bar cut at 80 columns, which would hide Info."""
    assert bar_width(widest(), wide=False) <= NARROW_ROOM
