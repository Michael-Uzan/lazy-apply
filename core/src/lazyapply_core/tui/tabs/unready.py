"""What the dashboard says until every step is finished, and the notice when the last one is.

The dashboard used to refuse a posting in one sentence, after ``n`` was pressed. A new user met a
list that invited them to paste and then would not take it. Now it says first what is missing,
where that is done, and why it matters; ``n`` repeats it for whoever pressed on.

All three steps are listed, finished ones too, so it reads as the way there and not as a list of
faults. Every step's words come from ``steps``, so this and the bar cannot disagree. A provider's
reason may stand among them, hence the escape and the single line.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.markup import escape

from lazyapply_core.tui.tabs.steps import Step, steps
from lazyapply_core.tui.theme import PALETTE

if TYPE_CHECKING:
    from lazyapply_core.tui.session import Session

READY = "ready: press 4 to paste a posting"
"""Said once, when the last step is finished while the app runs."""

HEIGHTS = [(0, "-short"), (42, "-tall")]
"""A screen's class by its height, for the two that carry a message while a step is missing. The
settings with the panel over them need 42 lines at their full spacing; with fewer, the spacing goes
first, so the tab bar and the list under the message stay on the screen."""

_HEAD = "Almost there. Finish these before you paste a posting:"
_WHY = (
    "Postings are checked against your evidence. "
    "With none, every requirement would look like a gap."
)

_NAME_WIDTH = 8
"""The longest name of a step: "Settings", "Evidence"."""

_TODO_WIDTH = 23
"""Wide enough for "add your Anthropic key", the longest thing to do that is ours."""


def unready_markup(session: Session) -> str:
    """The message over the list of postings."""
    lines = "\n".join(_line(step) for step in steps(session))

    return f"{_HEAD}\n\n{lines}\n\n[{PALETTE['muted']}]{_WHY}[/]"


def refusal(session: Session) -> str:
    """Why no posting can be pasted: every unfinished step and its key."""
    missing = (step for step in steps(session) if not step.done)
    said = ", ".join(f"{_one_line(step.todo)} (press {step.tab.number})" for step in missing)

    return f"finish first: {said}"


def _line(step: Step) -> str:
    name = f"{step.tab.label:<{_NAME_WIDTH}}"
    if step.done:
        return f"    [{PALETTE['fit']}]✓[/] {name}   {escape(step.text)}"
    todo = escape(f"{_one_line(step.todo):<{_TODO_WIDTH}}")
    press = f"[{PALETTE['accent']}]press {step.tab.number}[/]"

    return f"    [{PALETTE['move-drop']}]✗[/] {name}   {todo}  {press}"


def _one_line(text: str) -> str:
    return " ".join(text.split())
