"""The polish screen over a scripted polisher: rounds, the check, accept, and leaving."""

from __future__ import annotations

import asyncio
import dataclasses
import threading
from collections.abc import Awaitable, Callable
from pathlib import Path

from textual.content import Content
from textual.pilot import Pilot
from textual.widgets import Static, TextArea

from evidence_fixtures import ANSWERS, TITLE
from lazyapply_core.polish.base import PolishError
from lazyapply_core.polish.request import PolishRequest
from lazyapply_core.polish.schema import AskedQuestion, PolishedStory
from lazyapply_core.service import Deps
from lazyapply_core.stories.templates import template_by_slug
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile import polish_menu
from lazyapply_core.tui.profile.polish_screen import Accepted, PolishScreen
from tui_fixtures import RecordingOpener, drive, make_session

RAW = {**ANSWERS, "role": "", "result": ""}
"""The owner's answers with two fields left to ask about."""

DRAFT = "Listed every variant and built shared components."


def _asked(field: str = "result", question: str = "What changed?") -> AskedQuestion:
    return AskedQuestion(field=field, question=question, example="teams stopped asking")


def _story(paragraph: str = DRAFT, *questions: AskedQuestion) -> PolishedStory:
    return PolishedStory(paragraph=paragraph, tags=[], questions=list(questions))


class Scripted:
    """Gives each call the next reply; an ``Event`` before a reply holds that call."""

    def __init__(self, *replies: object) -> None:
        self.replies = list(replies)
        self.briefs: list[str] = []
        self.finished = 0

    def polish(self, brief: str) -> PolishedStory:
        self.briefs.append(brief)
        reply = self.replies.pop(0)
        if isinstance(reply, tuple):
            reply[0].wait(5)
            reply = reply[1]
        self.finished += 1
        if isinstance(reply, Exception):
            raise reply
        assert isinstance(reply, PolishedStory)

        return reply


class Seen:
    def __init__(self, deps: Deps) -> None:
        self.deps = deps
        self.accepted: list[Accepted] = []
        self.results: list[dict[str, str] | None] = []
        self.refusal: str | None = None

    def accept(self, accepted: Accepted) -> str | None:
        self.accepted.append(accepted)

        return self.refusal


Scenario = Callable[[Pilot[None], PolishScreen, Seen], Awaitable[None]]


def _request(**changes: object) -> PolishRequest:
    template = template_by_slug("high-impact-work")
    assert template is not None
    values: dict[str, object] = {
        "template": template,
        "title": TITLE,
        "answers": dict(RAW),
        "job_title": None,
    }

    return PolishRequest(**{**values, **changes})


def _on_polish(
    tmp_path: Path,
    polisher: Scripted,
    scenario: Scenario,
    request: PolishRequest | None = None,
    wait: bool = True,
    size: tuple[int, int] = (150, 60),
) -> None:
    session = make_session(tmp_path, opener=RecordingOpener())
    deps = dataclasses.replace(session.deps, polisher=polisher)
    app = LazyApplyApp(session)
    seen = Seen(deps)

    async def run() -> None:
        async with app.run_test(size=size) as pilot:
            screen = PolishScreen(
                request or _request(), background=app.background, deps=deps, accept=seen.accept
            )
            await app.push_screen(screen, seen.results.append)
            if wait:
                await _idle(pilot, screen)
            await scenario(pilot, screen, seen)

    drive(run)


async def _until(pilot: Pilot[None], ready: Callable[[], bool]) -> None:
    for _ in range(300):
        await pilot.pause()
        if ready():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("timed out")


async def _idle(pilot: Pilot[None], screen: PolishScreen) -> None:
    await _until(pilot, lambda: not screen.busy)
    await pilot.pause()


def _draft(screen: PolishScreen) -> TextArea:
    return screen.query_one("#p-draft", TextArea)


def _box(screen: PolishScreen, i: int = 0) -> TextArea:
    return screen.query_one(f"#p-answer-{i}", TextArea)


def _status(screen: PolishScreen) -> str:
    return str(screen.query_one("#p-status", Static).render())


def _check(screen: PolishScreen) -> str:
    return str(screen.query_one("#p-check", Static).render())


def _shown(screen: PolishScreen) -> str:
    return "\n".join(str(each.render()) for each in screen.query(Static))


def _visible(screen: PolishScreen) -> str:
    """The text the terminal shows now, unlike ``_shown``, which reads every widget."""
    return "\n".join(strip.text for strip in screen._compositor.render_strips())


async def _redraft(pilot: Pilot[None], screen: PolishScreen) -> None:
    screen.set_focus(None)
    await pilot.press("r")
    await _idle(pilot, screen)


def test_opening_calls_once_and_shows_the_draft_and_its_questions(tmp_path: Path) -> None:
    """Catches a screen that waits for a key before calling, or shows questions
    without saying where an answer goes or what one looks like."""
    polisher = Scripted(_story(DRAFT, _asked()))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        assert len(polisher.briefs) == 1
        assert _draft(screen).text == DRAFT
        assert _draft(screen).read_only
        assert "What changed?" in _shown(screen)
        assert "→ goes into: Result" in _shown(screen)
        assert "e.g. teams stopped asking" in _box(screen).render_line(0).text
        assert polish_menu.KEYS in _shown(screen)

    _on_polish(tmp_path, polisher, scenario)


def test_letters_type_in_a_box_and_escape_leaves_it_first(tmp_path: Path) -> None:
    """Catches bindings that steal r, a and e from an answer being typed, and an
    esc that closes the screen from inside a box."""
    polisher = Scripted(_story(DRAFT, _asked()))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        await pilot.press("tab")
        assert screen.focused is _box(screen)
        await pilot.press("r", "a", "e")
        assert _box(screen).text == "rae"
        assert len(polisher.briefs) == 1 and not seen.accepted
        await pilot.press("escape")
        assert screen.focused is None and not seen.results

    _on_polish(tmp_path, polisher, scenario)


def test_answers_are_merged_declined_or_left_out(tmp_path: Path) -> None:
    """Catches an "I don't know" written into a field, where it would be searched
    and cited, and a skipped question recorded as declined or answered."""
    asked = (
        _asked("result", "What changed?"),
        _asked("role", "Did you lead it?"),
        _asked("tested how", "Checked how?"),
    )
    polisher = Scripted(_story(DRAFT, *asked), _story(DRAFT), _story(DRAFT))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        _box(screen, 0).text = "adopted by four teams"
        _box(screen, 1).text = "I don't know"
        await _redraft(pilot, screen)
        second = polisher.briefs[1]
        assert 'asks="Result" use="prose">\nadopted by four teams\n</answer>' in second
        assert "<question>Did you lead it?</question>" in second
        assert "Checked how?" not in second
        assert "I don't know" not in second
        assert "Checked how?" in _shown(screen) and _box(screen).text == ""
        assert not screen.query("#p-answer-1")
        await _redraft(pilot, screen)
        assert "<question>Did you lead it?</question>" in polisher.briefs[2]
        assert polisher.briefs[2].count("adopted by four teams") == 1

    _on_polish(tmp_path, polisher, scenario)


def test_a_claim_the_owner_did_not_make_blocks_accept_until_edited_out(tmp_path: Path) -> None:
    """Catches an accept that ignores the check, and a hand edit that is never
    checked again, so a fixed draft stays refused."""
    polisher = Scripted(_story("Built shared components and cut the time by 50%."))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        assert '✗ "50" isn\'t in your words' in _check(screen)
        await pilot.press("a")
        assert _status(screen) == polish_menu.FAILING
        assert not seen.accepted
        await pilot.press("e")
        assert screen.focused is _draft(screen) and not _draft(screen).read_only
        _draft(screen).text = "Built shared components."
        await pilot.pause()
        assert "✗" not in _check(screen)
        await pilot.press("escape", "a")
        await pilot.pause()
        assert [each.paragraph for each in seen.accepted] == ["Built shared components."]
        assert seen.accepted[0].tags == ("react", "storybook")
        assert seen.results == [None]

    _on_polish(tmp_path, polisher, scenario)


def test_questions_come_once_and_only_skipped_ones_stay(tmp_path: Path) -> None:
    """Catches a limit counted per draft: every redraft brought new questions, and the owner
    was at nine with no end in sight."""
    first = _story(DRAFT, _asked("result", "What changed?"), _asked("role", "Your part?"))
    again = _story("Listed every variant.", _asked("problem", "Anything else?"))
    polisher = Scripted(first, again, again)

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        _box(screen, 0).text = "teams stopped filing bugs"
        await _redraft(pilot, screen)
        assert "Your part?" in _shown(screen)
        assert "What changed?" not in _shown(screen)
        assert "Anything else?" not in _shown(screen)
        assert "<no_questions>" not in polisher.briefs[0]
        assert "<no_questions>" in polisher.briefs[1]
        _box(screen, 0).text = "i don't know"
        await _redraft(pilot, screen)
        assert not screen.query("#p-questions TextArea")
        assert polish_menu.NO_QUESTIONS in _shown(screen)

    _on_polish(tmp_path, polisher, scenario)


def test_a_first_call_that_failed_still_gets_its_questions(tmp_path: Path) -> None:
    """Catches the one round of questions being spent on a call that brought no draft."""
    polisher = Scripted(PolishError("usage limit"), _story(DRAFT, _asked()))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        await _redraft(pilot, screen)
        assert "<no_questions>" not in polisher.briefs[1]
        assert "What changed?" in _shown(screen)

    _on_polish(tmp_path, polisher, scenario)


def test_a_failed_claim_is_sent_with_the_next_round(tmp_path: Path) -> None:
    """Catches a redraft that does not tell the model what was refused, and a
    hand edit left on screen, or left editable, over the new draft."""
    polisher = Scripted(_story("Cut the time by 50%."), _story(DRAFT))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        await pilot.press("e")
        _draft(screen).text = "Cut the time by 70%."
        screen.set_focus(None)
        await pilot.press("r", "y")
        await _until(pilot, lambda: len(polisher.briefs) == 2)
        await _idle(pilot, screen)
        assert "<item>70</item>" in polisher.briefs[1]
        assert "<item>50</item>" not in polisher.briefs[1]
        assert _draft(screen).text == DRAFT
        assert _draft(screen).read_only

    _on_polish(tmp_path, polisher, scenario)


def test_a_hand_edited_draft_is_not_dropped_without_asking(tmp_path: Path) -> None:
    """Catches an esc or an r that throws away a draft the owner rewrote: it is in no
    file and in no answer, so nothing brings it back."""
    polisher = Scripted(_story(DRAFT))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        await pilot.press("e")
        _draft(screen).text = "Built it my way."
        await pilot.press("escape")
        for key in ("r", "escape"):
            await pilot.press(key)
            await pilot.pause()
            assert isinstance(pilot.app.screen, Confirm)
            await pilot.press("n")
            await pilot.pause()
            assert pilot.app.screen is screen
            assert _draft(screen).text == "Built it my way."
        assert len(polisher.briefs) == 1 and not seen.results
        await pilot.press("escape", "y")
        await _until(pilot, lambda: bool(seen.results))
        assert not isinstance(pilot.app.screen, Confirm | PolishScreen)

    _on_polish(tmp_path, polisher, scenario)


def test_a_redraft_with_no_text_keeps_the_draft_before_it(tmp_path: Path) -> None:
    """Catches a good draft replaced by nothing, on a screen with no question left to
    answer and a line saying that ``a`` accepts it."""
    polisher = Scripted(_story(DRAFT, _asked()), _story(""))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        _box(screen).text = "i don't know"
        await _redraft(pilot, screen)
        assert _draft(screen).text == DRAFT
        assert _status(screen) == polish_menu.NOTHING_NEW
        await pilot.press("a")
        await pilot.pause()
        assert [each.paragraph for each in seen.accepted] == [DRAFT]

    _on_polish(tmp_path, polisher, scenario)


def test_an_empty_draft_cannot_be_accepted(tmp_path: Path) -> None:
    """Catches accepting a blank paragraph, which passes the check and would
    replace the owner's story with nothing."""
    polisher = Scripted(_story(""))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        await pilot.press("a")
        assert _status(screen) == polish_menu.EMPTY
        assert not seen.accepted and not seen.results

    _on_polish(tmp_path, polisher, scenario)


def test_an_error_keeps_typed_answers_and_r_calls_again(tmp_path: Path) -> None:
    """Catches an error that wipes the boxes or leaves "polishing…" up, and a
    retry that merges the same answer twice."""
    polisher = Scripted(
        _story(DRAFT, _asked()),
        PolishError("usage limit reached"),
        RuntimeError("boom"),
        _story(DRAFT),
    )

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        _box(screen).text = "adopted by four teams"
        await _redraft(pilot, screen)
        assert _status(screen) == "usage limit reached"
        assert _box(screen).text == "adopted by four teams"
        assert not _box(screen).read_only
        await _redraft(pilot, screen)
        assert _status(screen) == "RuntimeError: boom"
        await _redraft(pilot, screen)
        assert polisher.briefs[3].count("adopted by four teams") == 1
        assert _status(screen) == ""

    _on_polish(tmp_path, polisher, scenario)


def test_a_failed_first_call_can_be_retried_and_nothing_accepted(tmp_path: Path) -> None:
    """Catches a screen stuck with no draft after the first error, or one that
    accepts when there is nothing to accept."""
    polisher = Scripted(PolishError("not logged in"), _story(DRAFT))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        assert _status(screen) == "not logged in"
        await pilot.press("a")
        assert _status(screen) == polish_menu.EMPTY and not seen.accepted
        await _redraft(pilot, screen)
        assert _draft(screen).text == DRAFT

    _on_polish(tmp_path, polisher, scenario)


def test_keys_wait_while_a_call_runs(tmp_path: Path) -> None:
    """Catches a second call started over the first, an accept of the draft being
    replaced, and typing into a box whose answer is already sent."""
    gate = threading.Event()
    polisher = Scripted(_story(DRAFT, _asked()), (gate, _story(DRAFT)))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        screen.set_focus(None)
        await pilot.press("r")
        assert _status(screen) == "polishing…"
        assert _box(screen).read_only and _draft(screen).read_only
        await pilot.press("r", "a", "e")
        assert len(polisher.briefs) == 2 and not seen.accepted
        assert _draft(screen).read_only and _status(screen) == "polishing…"
        gate.set()
        await _idle(pilot, screen)
        assert _status(screen) == ""

    _on_polish(tmp_path, polisher, scenario)


def test_esc_gives_back_typed_answers_but_no_non_answers(tmp_path: Path) -> None:
    """Catches typing lost on esc, or "not sure" handed back into the form."""
    polisher = Scripted(_story(DRAFT, _asked(), _asked("role", "Did you lead it?")))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        _box(screen, 0).text = "adopted by four teams"
        _box(screen, 1).text = "not sure"
        await pilot.press("escape")
        await pilot.pause()
        assert seen.results == [{**RAW, "result": "adopted by four teams"}]

    _on_polish(tmp_path, polisher, scenario)


def test_accept_counts_answers_not_yet_sent(tmp_path: Path) -> None:
    """Catches a check that ignores what is typed in the boxes, and an accept that
    drops it."""
    polisher = Scripted(_story("Built shared components for 4 teams.", _asked()))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        assert "✗" in _check(screen)
        _box(screen).text = "used by 4 teams"
        await pilot.pause()
        assert "✗" not in _check(screen)
        await pilot.press("a")
        await pilot.pause()
        assert seen.accepted[0].answers == {**RAW, "result": "used by 4 teams"}

    _on_polish(tmp_path, polisher, scenario)


def test_a_refused_accept_says_why_and_keeps_the_draft(tmp_path: Path) -> None:
    """Catches a screen that closes although nothing was saved."""
    polisher = Scripted(_story(DRAFT))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        seen.refusal = "[red] northwind.md changed outside"
        await pilot.press("a")
        await pilot.pause()
        assert _status(screen) == "[red] northwind.md changed outside"
        assert _draft(screen).text == DRAFT
        assert not seen.results

    _on_polish(tmp_path, polisher, scenario)


def test_a_late_answer_does_not_reach_a_second_screen(tmp_path: Path) -> None:
    """Catches a result matched by screen type alone: the first story's draft
    would appear on the second story's screen."""
    first, second = threading.Event(), threading.Event()
    polisher = Scripted((first, _story("First story.")), (second, _story("Second story.")))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        await _until(pilot, lambda: len(polisher.briefs) == 1)
        await pilot.press("escape")
        later = PolishScreen(
            _request(),
            background=pilot.app.background,  # type: ignore[attr-defined]
            deps=seen.deps,
            accept=seen.accept,
        )
        await pilot.app.push_screen(later)
        await _until(pilot, lambda: len(polisher.briefs) == 2)
        first.set()
        await _until(pilot, lambda: polisher.finished == 1)
        await asyncio.sleep(0.1)
        await pilot.pause()
        assert _draft(later).text == ""
        assert later.busy
        second.set()
        await _idle(pilot, later)
        assert _draft(later).text == "Second story."

    _on_polish(tmp_path, polisher, scenario, wait=False)


def test_brackets_from_a_model_or_a_file_show_as_typed(tmp_path: Path) -> None:
    """Catches a question, label, example or title handed to a widget as markup:
    "[red]" would vanish, or a stray bracket close the app."""
    template = _request().template
    fields = tuple(
        field.model_copy(update={"label": "[red] Result"}) if field.key == "result" else field
        for field in template.fields
    )
    asked = AskedQuestion(field="result", question="[red] what [/x]?", example="[red] sample")
    polisher = Scripted(_story("Built [red] things.", asked))
    request = _request(
        template=template.model_copy(update={"fields": fields}), title="[red] rebuild"
    )

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        shown = _shown(screen)
        assert "[red] what [/x]?" in shown
        assert "→ goes into: [red] Result" in shown
        assert "[red] rebuild" in shown
        assert "[red] sample" in _box(screen).render_line(0).text
        assert isinstance(_box(screen).placeholder, Content)
        assert _draft(screen).text == "Built [red] things."

    _on_polish(tmp_path, polisher, scenario, request=request)


LONG = " ".join(["Built shared components."] * 60) + " Kept tailword."
"""A draft far taller than an 80x24 terminal."""


def test_a_tool_typed_under_a_question_becomes_a_tag(tmp_path: Path) -> None:
    """Catches tags fixed when the draft arrived: a tool typed after that is saved in the
    answers and never searched."""
    polisher = Scripted(_story(DRAFT, _asked("tools", "Any other tools?")))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        _box(screen).text = "figma"
        await pilot.pause()
        await pilot.press("a")
        await pilot.pause()
        assert seen.accepted[0].answers["tools"] == "react, storybook, figma"
        assert seen.accepted[0].tags == ("react", "storybook", "figma")

    _on_polish(tmp_path, polisher, scenario)


def test_a_long_draft_is_read_to_the_end_without_editing(tmp_path: Path) -> None:
    """Catches a capped draft box that cannot take focus: the owner accepts a tail they
    could not read. Also catches a fix that takes tab's first stop from the answers."""
    polisher = Scripted(_story(LONG, _asked()))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        assert "tailword" not in _visible(screen)
        await pilot.press("tab")
        assert screen.focused is _box(screen)
        await pilot.press("escape", "home")
        for _ in range(60):
            if "tailword" in _visible(screen):
                break
            await pilot.press("down")
        assert "tailword" in _visible(screen)
        assert _draft(screen).read_only
        await pilot.press("a")
        await pilot.pause()
        assert seen.accepted

    _on_polish(tmp_path, polisher, scenario, size=(80, 24))


def test_a_new_draft_is_shown_from_its_top(tmp_path: Path) -> None:
    """Catches a redraft that leaves the screen scrolled to the question just answered, so
    the new text arrives above the top edge."""
    polisher = Scripted(_story(LONG), _story("Newdraft. " + LONG))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        main = screen.query_one("#p-main")
        main.scroll_end(animate=False)
        await pilot.pause()
        assert main.scroll_y > 0
        await pilot.press("r")
        await _idle(pilot, screen)
        await pilot.pause()
        assert "Newdraft" in _visible(screen)

    _on_polish(tmp_path, polisher, scenario, size=(80, 24))


def test_the_cursor_stays_on_screen_while_editing_a_long_draft(tmp_path: Path) -> None:
    """Catches a draft box grown to the whole text while edited: it never scrolls itself,
    so the cursor walks off the bottom of the terminal."""
    polisher = Scripted(_story(LONG))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        await pilot.press("e")
        await pilot.press(*["down"] * 80)
        await pilot.pause()
        assert "tailword" in _visible(screen)

    _on_polish(tmp_path, polisher, scenario, size=(80, 24))


def test_a_long_list_of_failures_scrolls_into_view(tmp_path: Path) -> None:
    """Catches a side panel that cuts the list off, hiding why the draft is refused."""
    numbers = " ".join(f"Cut it by {n}%." for n in range(31, 71))
    polisher = Scripted(_story(numbers))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        last = '✗ "70"'
        assert last not in _visible(screen)
        await pilot.press(*["pagedown"] * 8)
        await pilot.pause()
        assert last in _visible(screen)

    _on_polish(tmp_path, polisher, scenario, size=(80, 24))


def test_the_refusal_line_goes_once_the_check_passes(tmp_path: Path) -> None:
    """Catches "not accepted" left beside a ✓, which reads as still refused."""
    polisher = Scripted(_story("Built shared components for 4 teams.", _asked()))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        await pilot.press("a")
        assert _status(screen) == polish_menu.FAILING
        _box(screen).text = "used by 4 teams"
        await pilot.pause()
        assert _status(screen) == ""

    _on_polish(tmp_path, polisher, scenario)


def test_typing_keeps_an_error_and_a_refusal_on_screen(tmp_path: Path) -> None:
    """Catches a status cleared on any keystroke: why nothing was saved, or why there is
    no new draft, would vanish before it is read."""
    polisher = Scripted(_story(DRAFT, _asked()), PolishError("usage limit reached"))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        seen.refusal = "northwind.md changed outside"
        await pilot.press("a")
        _box(screen).text = "x"
        await pilot.pause()
        assert _status(screen) == "northwind.md changed outside"
        await _redraft(pilot, screen)
        _box(screen).text = "xy"
        await pilot.pause()
        assert _status(screen) == "usage limit reached"

    _on_polish(tmp_path, polisher, scenario)


def test_an_edited_draft_is_out_of_reach_while_it_is_redrafted(tmp_path: Path) -> None:
    """Catches a draft still focusable during the call because it had been edited: focus
    stays on a box about to be replaced and locked, where tab and letters mislead."""
    gate = threading.Event()
    polisher = Scripted(_story(DRAFT, _asked()), (gate, _story(DRAFT, _asked())))

    async def scenario(pilot: Pilot[None], screen: PolishScreen, seen: Seen) -> None:
        await pilot.press("e")
        screen.action_redraft()
        await pilot.pause()
        assert screen.focused is None
        await pilot.press("tab")
        assert screen.focused is not _draft(screen)
        gate.set()
        await _idle(pilot, screen)
        assert not _draft(screen).can_focus and screen.focused is not _draft(screen)

    _on_polish(tmp_path, polisher, scenario)
