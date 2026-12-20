"""The paste dialog: a posting, and whether to review it before export.

Deep by default, because a CV the owner has not read should not reach
``out/`` unless they asked for that. The settings screen may make quick the
default; a posting being edited keeps its own mode either way.

Submitting only hands the text back; the dashboard writes the job folder
and wakes the queue, so the dialog closes at once instead of waiting a
minute for the pipeline.

A blank paste is refused here, with a notice: queued, it would fail
extraction a minute later with a far less useful message.

The link field fills itself with the first web link in the pasted text
(``jobs/link.py``) until the owner changes it; what they leave there wins,
and so does leaving it empty. A link
that is not a web address is refused here too, because ``l`` hands it to the
browser long after this box is gone.

The same box edits a waiting posting (``e``), opened with its text, link and
mode. One that has run is shown by ``posting_view.py`` instead, with no field
to type into.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.events import Click
from textual.screen import ModalScreen
from textual.widgets import Input, Static, TextArea

from lazyapply_core.domain import Mode
from lazyapply_core.jobs.link import find_url, is_link
from lazyapply_core.tui.theme import PALETTE

MODE_WORDS: dict[Mode, str] = {
    Mode.DEEP: "deep — review it before anything reaches out/",
    Mode.QUICK: "quick — write the PDF to out/ straight away",
}


@dataclass(frozen=True)
class Pasted:
    posting: str
    mode: Mode
    url: str | None


class PasteScreen(ModalScreen[Pasted | None]):
    DEFAULT_CSS = """
    PasteScreen { align: center middle; }
    #paste-box {
        width: 90%; height: 80%; padding: 1 2;
        border: round $c-accent; background: $c-side-panel;
    }
    #paste-box > TextArea { height: 1fr; margin: 1 0; }
    #paste-box > Input { margin-bottom: 1; }
    #paste-mode, #paste-keys { height: auto; }
    #paste-keys { color: $c-muted; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+s", "submit", priority=True, show=False),
        Binding("ctrl+t", "toggle_mode", priority=True, show=False),
        Binding("escape", "cancel", show=False),
    ]

    def __init__(self, initial: Pasted | None = None, *, default_mode: Mode = Mode.DEEP) -> None:
        super().__init__()
        self._initial = initial
        self.mode = initial.mode if initial else default_mode
        self._filled = (find_url(initial.posting) or "") if initial else ""
        """What this box would put in the link field by itself. A field holding
        anything else, empty included, is the owner's and is left alone."""

    def compose(self) -> ComposeResult:
        if self._initial is not None:
            title, keys = "edit the posting", "ctrl+s save   ctrl+t deep / quick   esc cancel"
        else:
            title, keys = (
                "paste a posting",
                "ctrl+s add to the queue   ctrl+t deep / quick   esc cancel",
            )
        with Vertical(id="paste-box") as box:
            box.border_title = title
            yield Static(id="paste-mode")
            yield TextArea(id="paste-text")
            yield Input(placeholder="link to the posting (optional)", id="paste-url")
            yield Static(keys, id="paste-keys")

    def on_mount(self) -> None:
        if self._initial is not None:
            self.query_one(TextArea).text = self._initial.posting
            self.query_one(Input).value = self._initial.url or ""
        self._show_mode()
        self.query_one(TextArea).focus()

    def _show_mode(self) -> None:
        hint = f"[{PALETTE['muted']}]   ctrl+t or click to switch[/]"
        line = f"mode: [b {PALETTE['accent']}]{MODE_WORDS[self.mode]}[/]{hint}"
        self.query_one("#paste-mode", Static).update(line)

    def on_click(self, event: Click) -> None:
        if event.widget is not None and event.widget.id == "paste-mode":
            self.action_toggle_mode()

    def action_toggle_mode(self) -> None:
        self.mode = Mode.QUICK if self.mode is Mode.DEEP else Mode.DEEP
        self._show_mode()

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        self._fill_link()

    def _fill_link(self) -> None:
        field = self.query_one(Input)
        if field.value.strip() == self._filled:
            self._filled = find_url(self.query_one(TextArea).text) or ""
            field.value = self._filled

    def action_submit(self) -> None:
        text = self.query_one(TextArea).text
        if not text.strip():
            self.notify("nothing pasted yet", severity="warning")
            return
        self._fill_link()  # a paste saved at once may not have filled it yet
        url = self.query_one(Input).value.strip()
        if url and not is_link(url):
            self.notify("the link must start with http:// or https://", severity="warning")
            return
        self.dismiss(Pasted(posting=text, mode=self.mode, url=url or None))

    def action_cancel(self) -> None:
        self.dismiss(None)
