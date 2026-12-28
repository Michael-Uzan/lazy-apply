"""A polisher with no model, for tests and ``--fake``.

Its paragraph is the prose answers it was sent, read back out of the brief and joined. So the
draft says nothing the owner did not and passes ``check``, and it changes when an answer does,
which a canned paragraph would not. It keeps every brief, for a test to assert on.
"""

from __future__ import annotations

import re

from lazyapply_core.polish.schema import AskedQuestion, PolishedStory

_PROSE_ANSWER = re.compile(
    r'<answer field="[^"]*" asks="[^"]*" use="prose">\n(.*?)\n</answer>', re.DOTALL
)

_QUESTION = AskedQuestion(
    field="result",
    question="What changed once it was in use?",
    example="people stopped asking for help with it",
)


class FakePolisher:
    def __init__(self) -> None:
        self.briefs: list[str] = []

    def polish(self, brief: str) -> PolishedStory:
        self.briefs.append(brief)
        answers = (found.strip() for found in _PROSE_ANSWER.findall(brief))
        sentences = (
            answer if answer.endswith((".", "!", "?")) else f"{answer}."
            for answer in answers
            if answer
        )
        paragraph = " ".join(sentences)

        return PolishedStory(paragraph=paragraph, tags=[], questions=[_QUESTION])
