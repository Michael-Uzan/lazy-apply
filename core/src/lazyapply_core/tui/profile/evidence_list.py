"""The evidence tab's list of stories, and finding the row a story now stands for.

Split from the pane, which keeps what depends on typing: the list only shows rows and says which
was chosen, and ``find_row`` is the one rule for following a story across a reread (same file
and title; a row with no title stands for the first row of its file). A row without a title (a
broken file, a position with no file) is followed by its path in the list.
"""

from __future__ import annotations

from pathlib import Path

from rich.text import Text
from textual.message import Message
from textual.widgets import OptionList
from textual.widgets.option_list import Option

from lazyapply_core.tui.profile.evidence_menu import Entry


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
