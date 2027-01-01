"""One story's polish: the draft, what the check says of it, and a box under each question.

The screen holds no story file and saves nothing. It is given a request, ``accept`` and what a
call needs, and gives back either nothing (accepted) or the answers to put back in the form, so
that leaving loses no answer. A draft rewritten by hand has nowhere to go back to, so ``esc`` and
``r`` ask before dropping one. What the typed answers mean is ``polish_menu``'s; whether the
draft says too much is ``polish.check``'s, run again here on every edit because a draft fixed by
hand has to be able to pass.

A call takes a while, on a thread, and the owner may leave before it ends and open another story.
So its result is a message to the app, which hands it to any polish screen, and each call carries
a token: a screen takes only the answer to its own latest call. Matching on the screen's type
would put one story's draft on another. While a call runs every box is read-only, because the
answers are already sent and the next draft replaces them: typing then would be lost unseen.

The owner is to read the whole draft before accepting it, so its box is as tall as its text and
the arrows scroll the screen. It was capped and unfocusable until ``e`` once, and on a small
terminal the end of a long draft could not be read at all. Only while focused, which takes
``e``, is it capped: a text box follows its cursor inside itself, never the panel around it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Static, TextArea

from lazyapply_core.polish.check import Failure, check_draft
from lazyapply_core.polish.request import Draft, PolishRequest, tags_for
from lazyapply_core.service import Deps
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile import polish_menu
from lazyapply_core.tui.profile.polish_call import Polished, call
from lazyapply_core.tui.profile.polish_questions import QuestionBoxes
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.tabs.bar import TabBar, TypingChanged
from lazyapply_core.tui.tabs.names import Tab


@dataclass(frozen=True)
class Accepted:
    """The draft the owner took, with every answer it was checked against."""

    paragraph: str
    tags: tuple[str, ...]
    answers: dict[str, str]


class PolishScreen(Screen[dict[str, str] | None]):
    AUTO_FOCUS = ""
    DEFAULT_CSS = """
    PolishScreen { background: $c-background; padding: 1 2; }
    #p-head { height: auto; background: $c-bars; color: $c-accent; padding: 0 2; }
    #p-main { width: 1fr; margin-top: 1; }
    #p-side { width: 40; margin: 1 0 0 2; padding: 0 2; background: $c-side-panel; }
    #p-draft { height: auto; background: $c-bars; }
    #p-draft:focus { max-height: 12; }
    #p-asking { color: $c-warning; margin-top: 1; }
    #p-status { height: auto; color: $c-warning; }
    #p-keys { height: auto; background: $c-bars; color: $c-muted; padding: 0 2; }
    PolishScreen .label { color: $c-muted; }
    PolishScreen .question { margin-top: 1; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("r", "redraft", show=False),
        Binding("a", "accept", show=False),
        Binding("e", "edit", show=False),
        Binding("escape", "back", show=False),
        Binding("up", "read('up')", show=False),
        Binding("down", "read('down')", show=False),
        Binding("pageup", "read('page_up')", show=False),
        Binding("pagedown", "read('page_down')", show=False),
        Binding("home", "read('home')", show=False),
        Binding("end", "read('end')", show=False),
    ]

    def __init__(
        self,
        request: PolishRequest,
        *,
        background: Background,
        deps: Deps,
        accept: Callable[[Accepted], str | None],
        kept: str = polish_menu.KEPT,
    ) -> None:
        super().__init__()
        self._request = request
        """The answers as of the last call that succeeded; the boxes are not in it yet."""
        self._given = request.answers
        """The answers the form already holds."""
        self._background = background
        self._deps = deps
        self._accept = accept
        self._kept = kept
        self._token: object | None = None
        self._tags: tuple[str, ...] = ()
        self._failures: tuple[Failure, ...] = ()
        self._drafted = ""
        """The draft as the model sent it: a box that differs was edited by hand."""
        self._round = 0
        self._editing = False
        self._said = ""

    @property
    def busy(self) -> bool:
        return self._token is not None

    @property
    def title_of_story(self) -> str:
        return self._request.title

    def use(self, session: Session) -> None:
        """Settings changed: the next draft is asked for with ``session``. A model may be
        changed on Settings just because the one here is gone."""
        self._deps = session.deps

    def dirty(self) -> bool:
        """True when a quit would lose something the owner wrote: an answer, sent already or
        not, or a draft changed by hand."""
        if not self.is_mounted:
            return False
        answered = self._current().answers != self._given

        return answered or self.query_one("#p-draft", TextArea).text != self._drafted

    def compose(self) -> ComposeResult:
        yield TabBar(Tab.EVIDENCE)
        yield Static(polish_menu.heading(self._request.title, 0), id="p-head", markup=False)
        with Horizontal():
            with VerticalScroll(id="p-main", can_focus=False):
                yield Static("Draft", classes="label")
                draft = TextArea(id="p-draft", read_only=True)
                draft.can_focus = False
                yield draft
                yield Static(id="p-asking", markup=False)
                yield QuestionBoxes(id="p-questions")
            with VerticalScroll(id="p-side", can_focus=False):
                yield Static(polish_menu.CHECK_TITLE, classes="label")
                yield Static(id="p-check", markup=False)
                yield Static(self._kept, classes="label question", markup=False)
        yield Static(id="p-status", markup=False)
        yield Static(polish_menu.KEYS, id="p-keys", markup=False)

    def on_mount(self) -> None:
        self._send(self._request)

    # -- the call --------------------------------------------------------------

    def _send(self, request: PolishRequest) -> None:
        token = object()
        self._token = token
        self._lock()
        self._say(polish_menu.POLISHING)
        self._background.run(lambda: self._background.post(call(token, request, self._deps)))

    async def polished(self, message: Polished) -> None:
        """A call ended. Ignored unless it is this screen's latest."""
        if message.token is not self._token:
            return
        said = message.error
        if message.draft is not None:
            said = await self._show(message.sent, message.draft)
        self._token = None
        self._lock()
        self._say(said)

    async def _show(self, sent: PolishRequest, draft: Draft) -> str:
        """Show what came back; returns what to say of it. A redraft with no text leaves the
        draft before it, which may be a good one and is gone once replaced."""
        # ``sent`` already holds what the old boxes said, and ``show`` stops counting them.
        self._request = sent.model_copy(update={"ask": False})
        boxes = self.query_one(QuestionBoxes)
        questions = draft.questions if sent.ask else polish_menu.skipped(boxes.typed())
        await boxes.show(questions)
        nothing_new = self._round > 0 and not draft.paragraph
        if not nothing_new:
            self._tags = draft.tags
            self._round += 1
            self._drafted = draft.paragraph
            self.query_one("#p-draft", TextArea).text = draft.paragraph
        self._editing = False
        head = polish_menu.heading(sent.title, self._round)
        self.query_one("#p-head", Static).update(head)
        self.query_one("#p-asking", Static).update(polish_menu.asking(len(questions)))
        self.query_one("#p-main", VerticalScroll).scroll_home(animate=False)
        self._recheck()
        self.post_message(TypingChanged())

        return polish_menu.NOTHING_NEW if nothing_new else ""

    # -- what is on screen -----------------------------------------------------

    def _current(self) -> PolishRequest:
        """The request with what is typed in the boxes now."""
        typed = self.query_one(QuestionBoxes).typed()

        return polish_menu.taken_in(self._request, typed)

    def _recheck(self) -> None:
        text = self.query_one("#p-draft", TextArea).text
        lines = ""
        self._failures = ()
        if text.strip():
            self._failures = check_draft(text, self._current())
            lines = polish_menu.check_lines(self._failures)
        self.query_one("#p-check", Static).update(lines)
        self._drop_stale_refusal(text)

    def _drop_stale_refusal(self, text: str) -> None:
        """A reason for not accepting that no longer holds. A model's error and ``accept``'s
        own refusal are not the screen's to judge, so they stay until the next key."""
        passes = self._said == polish_menu.FAILING and not self._failures
        filled = self._said == polish_menu.EMPTY and bool(text.strip())
        if passes or filled:
            self._say("")

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        self._recheck()
        self.post_message(TypingChanged())

    def _lock(self) -> None:
        self.query_one(QuestionBoxes).set_locked(self.busy)
        editable = self._editing and not self.busy
        draft = self.query_one("#p-draft", TextArea)
        draft.read_only = not editable
        draft.can_focus = editable
        if not editable and draft.has_focus:
            self.set_focus(None)

    def _say(self, text: str) -> None:
        self._said = text
        self.query_one("#p-status", Static).update(text)

    # -- keys ------------------------------------------------------------------

    def action_redraft(self) -> None:
        if not self.busy:
            self._unless_edited(polish_menu.REDRAFT_QUESTION, self._redraft)

    def _redraft(self) -> None:
        self._recheck()
        failed = tuple(failure.text for failure in self._failures)
        self._send(self._current().model_copy(update={"failed": failed}))

    def action_accept(self) -> None:
        if self.busy:
            return
        self._recheck()
        paragraph = self.query_one("#p-draft", TextArea).text.strip()
        if not paragraph:
            self._say(polish_menu.EMPTY)
        elif self._failures:
            self._say(polish_menu.FAILING)
        else:
            current = self._current()
            tags = tags_for(self._tags, current)
            refusal = self._accept(Accepted(paragraph, tags, current.answers))
            if refusal is None:
                self.dismiss(None)
            else:
                self._say(refusal)

    def action_edit(self) -> None:
        if self.busy:
            return
        if not self._round:
            self._say(polish_menu.NO_DRAFT)
            return
        self._editing = True
        self._lock()
        self._say("")
        self.query_one("#p-draft", TextArea).focus()

    def action_read(self, move: str) -> None:
        """Scroll the draft and questions, and the check beside them. A box being typed in
        takes these keys itself."""
        for panel in self.query(VerticalScroll):
            getattr(panel, f"scroll_{move}")(animate=False)

    def action_back(self) -> None:
        if self.focused is not None:
            self.set_focus(None)
            return
        self._unless_edited(polish_menu.LEAVE_QUESTION, self._leave)

    def _leave(self) -> None:
        self.dismiss(self._current().answers)

    def _unless_edited(self, question: str, then: Callable[[], None]) -> None:
        """Run ``then`` now, or after a yes when it drops a draft edited by hand."""
        if self.query_one("#p-draft", TextArea).text == self._drafted:
            then()
            return

        def answered(yes: bool | None) -> None:
            if yes:
                then()

        self.app.push_screen(Confirm(question), answered)
