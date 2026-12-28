"""The questions under a draft: what is asked, where the answer goes, and a box for it.

Apart from the screen because the screen has enough to hold, and these boxes are one thing: they
arrive together with a draft, are read together and are locked together. What the typed text
means is not decided here but in ``polish_menu``.
"""

from __future__ import annotations

from textual.containers import Vertical
from textual.content import Content
from textual.widget import Widget
from textual.widgets import Static, TextArea

from lazyapply_core.polish.request import Question
from lazyapply_core.tui.profile import polish_menu


class QuestionBoxes(Vertical):
    DEFAULT_CSS = """
    QuestionBoxes { height: auto; }
    QuestionBoxes TextArea { height: 4; background: $c-bars; }
    QuestionBoxes .text-area--placeholder { color: $c-placeholder; text-style: italic; }
    """

    def __init__(self, *, id: str) -> None:
        super().__init__(id=id)
        self._questions: tuple[Question, ...] = ()

    async def show(self, questions: tuple[Question, ...]) -> None:
        """Replace the boxes. The old ones stop counting at once, before they are gone."""
        self._questions = ()
        await self.remove_children()
        widgets: list[Widget] = []
        for i, question in enumerate(questions):
            asked = f"{i + 1} · {question.text}"
            where = polish_menu.goes_into(question.label)
            # A string placeholder is read as markup; ``Content`` is shown as it is.
            example = Content(polish_menu.placeholder(question.example))
            widgets.append(Static(asked, classes="question", markup=False))
            widgets.append(Static(where, classes="label", markup=False))
            widgets.append(TextArea(id=f"p-answer-{i}", placeholder=example))
        await self.mount_all(widgets)
        self._questions = questions

    def typed(self) -> list[tuple[Question, str]]:
        """Each question with what its box holds now."""
        return [
            (question, self.query_one(f"#p-answer-{i}", TextArea).text)
            for i, question in enumerate(self._questions)
        ]

    def set_locked(self, locked: bool) -> None:
        for box in self.query(TextArea):
            box.read_only = locked
