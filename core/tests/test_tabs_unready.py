"""What the dashboard says while a step is missing, without a terminal."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from rich.text import Text

from lazyapply_core.tui.session import Session
from lazyapply_core.tui.tabs.needs import Needs
from lazyapply_core.tui.tabs.unready import refusal, unready_markup
from tui_fixtures import RecordingOpener, make_session


@pytest.fixture
def session(tmp_path: Path) -> Session:
    """The example with one job, no degree, no story and no key."""
    whole = make_session(tmp_path, opener=RecordingOpener())
    profile = whole.profile.model_copy(
        update={"positions": whole.profile.positions[:1], "education": ()}
    )

    return replace(whole, profile=profile, evidence={}, needs=Needs(voyage_key=False))


def plain(session: Session) -> str:
    return Text.from_markup(unready_markup(session)).plain


def test_the_block_is_the_spec_word_for_word(session: Session) -> None:
    """Catches a finished step sent back to its tab, columns that do not line up, and a list
    of crosses that never says why it matters."""
    assert plain(session) == (
        "Almost there. Finish these before you paste a posting:\n"
        "\n"
        "    ✗ Settings   add your Voyage key      press 1\n"
        "    ✓ Facts      1 job\n"
        "    ✗ Evidence   write one story          press 3\n"
        "\n"
        "Postings are checked against your evidence. "
        "With none, every requirement would look like a gap."
    )


def test_a_reason_stands_in_place_of_write_one_story(session: Session) -> None:
    """Catches a user told to write what they have written, and a provider's message read as
    markup or let loose over several lines."""
    waiting = replace(session, needs=Needs(), saved_stories=1, waiting="offline: [b]no\nroute[/b]")

    assert "    ✗ Evidence   offline: [b]no route[/b]  press 3" in plain(waiting)
    assert "write one story" not in plain(waiting)
    assert refusal(waiting) == "finish first: offline: [b]no route[/b] (press 3)"


def test_the_refusal_names_every_unfinished_step(session: Session) -> None:
    """Catches one step named at a time: the user finishes it and is refused again."""
    assert refusal(session) == (
        "finish first: add your Voyage key (press 1), write one story (press 3)"
    )
