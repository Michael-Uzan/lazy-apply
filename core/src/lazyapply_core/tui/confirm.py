"""A yes/no question, for the one key that deletes something the owner made.

``y`` confirms; ``n`` and ``esc`` do not. No default on ``enter``, so a key
pressed out of habit never deletes a pasted posting.
"""

from __future__ import annotations

from typing import ClassVar

from rich.markup import escape
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.screen import ModalScreen
from textual.widgets import Static

from lazyapply_core.tui.theme import styled


class Confirm(ModalScreen[bool]):
    DEFAULT_CSS = """
    Confirm { align: center middle; }
    Confirm > Static {
        width: auto; max-width: 70; padding: 1 3;
        border: round $c-warning; background: $c-side-panel;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("y", "answer(True)", show=False),
        Binding("n", "answer(False)", show=False),
        Binding("escape", "answer(False)", show=False),
    ]

    def __init__(self, question: str) -> None:
        super().__init__()
        self._question = question

    def compose(self) -> ComposeResult:
        yield Static(styled(f"{escape(self._question)}\n\n[b]y[/] yes   [b]n[/] no"))

    def action_answer(self, yes: bool) -> None:
        self.dismiss(yes)
