"""How the tab bar reads: each cell's words, and the cell as markup.

No widget here, so what the bar says and how wide it gets are tested without a terminal. There are
two forms. Wide is two lines, the name over what is in the tab. When the longest texts would not
fit, the bar is one line of names and marks. Which form to draw is decided from the longest texts
and never from the ones showing: a bar that changed its height when a posting finished would move
the whole screen under the reader.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from rich.markup import escape

from lazyapply_core.domain import Job
from lazyapply_core.tui.tabs.names import STEPS, Tab
from lazyapply_core.tui.tabs.steps import dashboard_text, ready, steps
from lazyapply_core.tui.theme import PALETTE, styled

if TYPE_CHECKING:
    from lazyapply_core.tui.session import Session

REVIEW_MAX = 20
"""The most characters of a company's name in the bar, so its width can be known beforehand."""

ARROW = "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK}"
"""Between the steps, and on to Dashboard and Review: the order is the order of the work."""

TALL_ARROW = "\u2572\n\u2571"
"""The same arrow over two lines. A character cannot stand between two rows, so in the wide bar a
single one stood beside the names and looked off centre."""

LINE = "│"
"""Before Info, which is not a step."""

SCREEN_PADDING = 4
"""The columns every screen leaves free at its two sides together."""

Mark = Literal["ok", "missing", ""]

_MARKS: dict[Mark, str] = {
    "ok": f"[{PALETTE['fit']}]✓[/]",
    "missing": f"[{PALETTE['move-drop']}]✗[/]",
    "": "",
}


@dataclass(frozen=True)
class Cell:
    tab: Tab
    text: str
    mark: Mark

    gray: bool
    """Drawn quietly: there is nothing to do in it yet. It still opens."""

    unsaved: bool = False
    """Something is typed there and not saved."""


def cells(
    session: Session,
    jobs: Sequence[Job],
    *,
    paused: bool,
    review: Job | None,
    unsaved: frozenset[Tab],
) -> tuple[Cell, ...]:
    """Every cell, left to right. ``review`` is the posting of the open CV."""
    marked = [
        Cell(step.tab, step.text, "ok" if step.done else "missing", False, step.tab in unsaved)
        for step in steps(session)
    ]
    dashboard = dashboard_text(session, jobs, paused=paused)
    open_cv = "no CV open" if review is None else _cut(review.company or review.title or "a CV")

    return (
        *marked,
        Cell(Tab.DASHBOARD, dashboard, "", gray=not ready(session)),
        Cell(Tab.REVIEW, open_cv, "", gray=review is None),
        Cell(Tab.INFO, "how it works", "", gray=False),
    )


def cell_markup(cell: Cell, *, open_tab: bool, wide: bool) -> str:
    """One cell: two lines when ``wide``, else its name and mark on one."""
    name = f"{cell.tab.number} {cell.tab.label}"
    muted = PALETTE["muted"]
    if open_tab:
        name = f"[b {PALETTE['accent']}]{name}[/]"
    elif cell.gray:
        name = f"[{muted}]{name}[/]"
    if cell.unsaved:
        name += f" [{PALETTE['warning']}]•[/]"
    mark = _MARKS[cell.mark]
    if not wide:
        return f"{name} {mark}" if mark else name
    under = f"[{muted}]{escape(cell.text)}[/]"

    return f" {name} \n {mark} {under} " if mark else f" {name} \n {under} "


def bar_width(drawn: Sequence[Cell], *, wide: bool) -> int:
    """The columns the bar takes with these cells, its separators included."""
    each = (styled(cell_markup(cell, open_tab=False, wide=wide)) for cell in drawn)
    texts = sum(max(line.cell_len for line in text.split("\n")) for text in each)

    return texts + len(ARROW) * (len(drawn) - 1)


def _cut(name: str) -> str:
    line = " ".join(name.split())

    return line if len(line) <= REVIEW_MAX else f"{line[: REVIEW_MAX - 1].rstrip()}…"


_LONGEST: dict[Tab, str] = {
    Tab.SETTINGS: "no Anthropic key",
    Tab.FACTS: "99 jobs, 99 degrees",
    Tab.EVIDENCE: "saved, not in use yet",
    Tab.DASHBOARD: "1 running, 99 ready",
    Tab.REVIEW: "x" * REVIEW_MAX,
    Tab.INFO: "how it works",
}
"""The longest text each tab is expected to hold. One posting runs at a time."""

WIDE_FROM: int = SCREEN_PADDING + bar_width(
    [Cell(tab, text, "ok" if tab in STEPS else "", False) for tab, text in _LONGEST.items()],
    wide=True,
)
"""The terminal width from which the bar has two lines."""
