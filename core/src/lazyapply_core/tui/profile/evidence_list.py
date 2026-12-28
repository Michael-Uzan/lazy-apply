"""The evidence tab's list of stories, and finding the row a story now stands for.

Split from the pane, which keeps what depends on typing: the list only shows rows and says
which was chosen, ``EvidenceColumn`` adds what its marks mean, and ``find_row`` is the one rule
for following a story across a reread (same file and title; a row with no title stands for the
first row of its file). A row without a title (a broken file, a position with no file) is
followed by its path in the list.
"""

from __future__ import annotations

from pathlib import Path

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from lazyapply_core.tui.profile.evidence_menu import OWN_MARK, POLISHED_MARK, Entry

LEGEND = f"{POLISHED_MARK} polished · {OWN_MARK} your words only"
"""What the marks in the list mean, said under it."""


class EvidenceColumn(Vertical):
    """The list with its legend under it: outside the list, so it is not a row and does not
    scroll away. One cell wider than the legend needs."""

    DEFAULT_CSS = """
    EvidenceColumn { width: 32; background: $c-side-panel; }
    EvidenceColumn > EvidenceList { height: 1fr; width: 1fr; background: $c-side-panel; }
    #ev-legend { height: auto; padding: 0 0 0 1; color: $c-muted; }
    """

    def compose(self) -> ComposeResult:
        yield EvidenceList(id="ev-list")
        yield Static(LEGEND, id="ev-legend", markup=False)


class EvidenceList(OptionList):
    """The stories, under a heading for each job and project; choosing one posts ``Picked``."""

    class Picked(Message):
        """A story (or a gap, or a broken file) was chosen in the list."""

        def __init__(self, entry: Entry) -> None:
            super().__init__()
            self.entry = entry

    def __init__(self, id: str | None = None) -> None:
        super().__init__(id=id)
        self._rows: dict[int, Entry] = {}

    def fill(self, rows: tuple[Entry, ...], keep: Entry | None = None) -> None:
        """Replace the list; the row ``keep`` stands for stays highlighted."""
        self.clear_options()
        self._rows = {}
        options: list[Option] = []
        heading = None
        for row in rows:
            if (row.group, row.heading) != heading:
                heading = (row.group, row.heading)
                options.append(Option(Text(row.heading, style="bold"), disabled=True))
            self._rows[len(options)] = row
            options.append(Option(_label(row)))
        self.add_options(options)
        row_now = None if keep is None else find_row(rows, keep.path, keep.title)
        for index, row in self._rows.items():
            if row is row_now:
                self.highlighted = index

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        entry = self._rows.get(event.option_index)
        if entry is not None:
            self.post_message(self.Picked(entry))


def find_row(rows: tuple[Entry, ...], path: Path, title: str | None) -> Entry | None:
    """The row now standing for ``title`` in ``path``: same file and title, or, for no title,
    the first row of the same file."""
    for row in rows:
        if row.path == path and (title is None or row.title == title):
            return row

    return None


def _label(row: Entry) -> Text:
    if row.title is None:
        return Text(f"! {row.path.name}", style="italic")
    flag = " !" if row.problem else ""

    return Text(f"{row.mark} {row.title}{flag}")
