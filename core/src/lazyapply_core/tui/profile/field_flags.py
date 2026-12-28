"""Marking one box as wrong: the red border and the sentence directly under it.

Split from ``facts_tab`` so the form's layout and the way it flags a field are
read apart. The flag is two widgets, the ``bad`` class on the ``Input`` and a
``Static`` mounted right after it, and they are always added and removed together;
a message left behind with no red border (or the reverse) is the stale state this
module exists to rule out. The message is a ``Text``, never markup: it can carry
the field's own example.

A rebuild of the form (``recompose``) removes every widget, flags included, so
nothing here outlives a card.
"""

from __future__ import annotations

from rich.text import Text
from textual.containers import VerticalScroll
from textual.widget import Widget
from textual.widgets import Input, Static

BAD = "bad"
"""The class that draws the red border (CSS lives on the screen)."""

ERROR_CLASS = "field-error"
"""The class of the message under a flagged box. The screen builds its CSS selector
from this constant."""


def _message_id(box: Input) -> str:
    return f"err-{box.id}"


def flag(box: Input, message: str) -> None:
    """Make ``box`` red and put ``message`` under it, replacing an older message.

    The parent is checked first, so a border never appears without its message."""
    holder = box.parent
    if not isinstance(holder, Widget):
        return
    box.add_class(BAD)
    existing = holder.query(f"#{_message_id(box)}")
    if existing:
        existing.first(Static).update(Text(message))
    else:
        holder.mount(Static(Text(message), id=_message_id(box), classes=ERROR_CLASS), after=box)


async def unflag(box: Input) -> None:
    """Take the red border and the message off ``box``, returning once the message is gone.

    Awaited for the reason ``clear_flags`` is: a ``flag`` right after a merely
    scheduled removal would update the message that is about to be deleted."""
    box.remove_class(BAD)
    if box.parent is not None:
        await box.parent.query(f"#{_message_id(box)}").remove()


async def clear_flags(tab: VerticalScroll) -> None:
    """Unflag every box in ``tab``, and return only once the messages are gone.

    ``remove`` merely schedules; a ``flag`` straight after would update a message
    the pending removal then deleted, leaving a red box with no sentence."""
    for box in tab.query(Input).results(Input):
        box.remove_class(BAD)
    await tab.query(f".{ERROR_CLASS}").remove()
