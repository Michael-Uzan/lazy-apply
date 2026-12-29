"""What the polish screen says, and what it makes of the answers typed under the questions.

No widgets and no model call, so the rule that matters most here is tested and read on its own:
what a typed answer turns into. A blank box is a question skipped. A non-answer ("I don't know")
is stored in no field, where it would be searched and cited, and is only listed so that the model
stops asking. Anything else is added to its field, after what the field already holds.

``taken_in`` never changes the request it is given. The screen keeps the answers of the last
call that succeeded and derives the rest from the boxes each time it needs them, so a call that
failed leaves nothing to undo and a second try cannot add the same answer twice. The alternative
was merging into the screen's state on ``r``, which has to remember what it already merged.
"""

from __future__ import annotations

from collections.abc import Sequence

from lazyapply_core.polish.answers import is_no_answer, merged
from lazyapply_core.polish.check import Failure
from lazyapply_core.polish.request import PolishRequest, Question

KEYS = (
    "0-5 tabs   tab next answer   r redraft with my answers   a accept draft   "
    "e edit draft by hand   esc keep my words, no polish"
)
"""The key line; every binding the screen has, in one place."""

POLISHING = "polishing…"
"""The status while a call runs, which is also why ``r``, ``a`` and ``e`` do nothing then."""

EMPTY = "there is no draft text to accept: answer a question and press r, or press e and write"
"""Said by ``a`` on a blank paragraph, which would replace the story with nothing."""

NO_DRAFT = "there is no draft to edit yet: r tries again"
"""Said by ``e`` when no call has succeeded."""

FAILING = "not accepted: the draft says things your words don't. e edits it, r redrafts"
"""Said by ``a`` while the check has failures."""

ANSWER_HINT = (
    "Answer in your own words, short is fine. “I don't know” or “no number” is a good answer: "
    "the draft just leaves that part out."
)
"""Under the count of questions, so that nobody makes a figure up to fill a box."""

NO_QUESTIONS = "No more questions. a accepts the draft, r writes it again, e edits it."
"""Over the empty question area, so that a finished polish looks finished."""

PASSED = "✓ nothing in the draft that your words don't say"
"""The check's line for a draft it found nothing in."""

CHECK_TITLE = "Code check (not AI)"
"""The heading of the side panel: the check is the part that does not take the model's word."""

KEPT = "Your words are kept\nThe story keeps your own answers beside the polished text."
"""The side panel's second note: accepting does not lose what was typed."""

KEPT_EDIT = (
    "Your edited text is kept\nWhen you accept, it takes the place of this story's old answers."
)
"""That note for a story edited in its file, where the old answers do go."""

NOTHING_NEW = "no new text came back, so this is the draft before. e edits it, r tries again"
"""The status after a redraft that brought an empty paragraph."""

REDRAFT_QUESTION = "write a new draft? your own edits to this one are lost"
"""Asked by ``r`` over a draft edited by hand, which is not sent to the model."""

LEAVE_QUESTION = "leave without accepting? your own edits to the draft are lost"
"""Asked by ``esc`` over the same: only answers go back to the form."""


def heading(title: str, round_number: int) -> str:
    """The top line: the story, and which draft this is."""
    if not round_number:
        return f"✨ polish · {title}"

    return f"✨ polish · {title}   draft {round_number}"


def asking(count: int) -> str:
    """The line over the questions, or that there are none left."""
    if not count:
        return NO_QUESTIONS
    noun = "question" if count == 1 else "questions"

    return f"AI has {count} {noun}. Answer any, skip any:\n{ANSWER_HINT}"


def skipped(typed: Sequence[tuple[Question, str]]) -> tuple[Question, ...]:
    """The questions left blank. They stay under the next draft, which brings no new ones."""
    return tuple(question for question, text in typed if not text.strip())


def goes_into(label: str) -> str:
    """Where an answer will be stored, by the field's name on the form."""
    return f"→ goes into: {label}"


def placeholder(example: str) -> str:
    """What an empty answer box shows, in the form's own manner."""
    return f"e.g. {example}" if example else ""


def check_lines(failures: Sequence[Failure]) -> str:
    """One line per unsupported claim, or the line saying there is none."""
    if not failures:
        return PASSED

    return "\n".join(f'✗ "{failure.text}" isn\'t in your words' for failure in failures)


def taken_in(request: PolishRequest, typed: Sequence[tuple[Question, str]]) -> PolishRequest:
    """``request`` with what was typed under each question: an answer in its field, a
    non-answer in the declined list, a blank in neither."""
    fields = {field.key: field for field in request.template.fields}
    answers = dict(request.answers)
    declined = list(request.declined)
    for question, text in typed:
        if not text.strip():
            continue
        if is_no_answer(text):
            declined.append(question.text)
        else:
            answers = merged(answers, fields[question.field], text)
    once = tuple(dict.fromkeys(declined))

    return request.model_copy(update={"answers": answers, "declined": once})
