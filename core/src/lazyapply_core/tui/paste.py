"""The paste dialog: a posting, and whether to review it before export.

Deep by default, because a CV the owner has not read should not reach
``out/`` unless they asked for that. Submitting only hands the text back; the
dashboard writes the job folder and wakes the queue, so the dialog closes at
once instead of waiting a minute for the pipeline.

A blank paste is refused here, with a notice: queued, it would fail
extraction a minute later with a far less useful message.
"""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Static, TextArea

from lazyapply_core.domain import Mode
from lazyapply_core.tui.theme import PALETTE

MODE_WORDS: dict[Mode, str] = {
    Mode.DEEP: "deep — review it before anything reaches out/",
    Mode.QUICK: "quick — write the PDF to out/ straight away",
}


class PasteScreen(ModalScreen[tuple[str, Mode] | None]):
    DEFAULT_CSS = """
    PasteScreen { align: center middle; }
    #paste-box {
        width: 90%; height: 80%; padding: 1 2;
        border: round $c-accent; background: $c-side-panel;
    }
    #paste-box > TextArea { height: 1fr; margin: 1 0; }
    #paste-mode, #paste-keys { height: auto; }
    #paste-keys { color: $c-muted; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+s", "submit", priority=True, show=False),
        Binding("ctrl+t", "toggle_mode", priority=True, show=False),
        Binding("escape", "cancel", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.mode = Mode.DEEP

    def compose(self) -> ComposeResult:
        with Vertical(id="paste-box") as box:
            box.border_title = "paste a posting"
            yield Static(id="paste-mode")
            yield TextArea(id="paste-text")
            yield Static(
                "ctrl+s add to the queue   ctrl+t deep / quick   esc cancel", id="paste-keys"
            )

    def on_mount(self) -> None:
        self._show_mode()
        self.query_one(TextArea).focus()

    def _show_mode(self) -> None:
        line = f"mode: [b {PALETTE['accent']}]{MODE_WORDS[self.mode]}[/]"
        self.query_one("#paste-mode", Static).update(line)

    def action_toggle_mode(self) -> None:
        self.mode = Mode.QUICK if self.mode is Mode.DEEP else Mode.DEEP
        self._show_mode()

    def action_submit(self) -> None:
        text = self.query_one(TextArea).text
        if not text.strip():
            self.notify("nothing pasted yet", severity="warning")
            return
        self.dismiss((text, self.mode))

    def action_cancel(self) -> None:
        self.dismiss(None)
