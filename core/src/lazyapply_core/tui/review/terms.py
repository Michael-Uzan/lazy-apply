"""Which term to emphasize, phrase to omit or link to open, when there is more than one.

A modal list over exactly the allowed terms, so a term the service would
refuse cannot be picked. ``links.py`` lists a line's links in it. The answer is the text chosen.
"""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.screen import ModalScreen
from textual.widgets import OptionList


class TermPicker(ModalScreen[str | None]):
    DEFAULT_CSS = """
    TermPicker { align: center middle; }
    TermPicker > OptionList {
        width: auto; min-width: 40; max-width: 90%; max-height: 20;
        border: round $c-accent; background: $c-side-panel;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "cancel")]

    def __init__(self, terms: tuple[str, ...], title: str = "emphasize with") -> None:
        super().__init__()
        self._terms = terms
        self._title = title

    def compose(self) -> ComposeResult:
        picker = OptionList(*self._terms, markup=False)
        picker.border_title = self._title
        yield picker

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(self._terms[event.option_index])

    def action_cancel(self) -> None:
        self.dismiss(None)
