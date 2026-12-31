"""The Info page's words: true to the settings in force, and to the CV the tool makes."""

from __future__ import annotations

import html
import re
from itertools import pairwise
from pathlib import Path

import pytest

from lazyapply_core.compose.render.assemble import TEMPLATE_DIR, assemble
from lazyapply_core.config import Thresholds
from lazyapply_core.home import home_dir
from lazyapply_core.tui.info.words import SAMPLE, changes, deciding, questions, steps
from lazyapply_core.tui.review.detail import MOVE_KEYS, move_label
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.theme import styled
from review_fixtures import ready_job
from tui_fixtures import RecordingOpener, make_session


def inside(line: str) -> str:
    """A sample line without its box and its bullet."""
    return line.strip("│").strip().removeprefix("•").strip()


def sample_headings() -> list[str]:
    """What follows each empty line of the sample."""
    lines = [inside(line) for line in SAMPLE[1:-1]]

    return [after for before, after in pairwise(lines) if not before]


def test_the_limits_are_the_ones_in_force() -> None:
    """Catches 80% and 70 typed into the text: a user who changed them would be told the old
    rule for every verdict."""
    usual = styled(deciding(Thresholds())).plain
    changed = styled(deciding(Thresholds(generate_at=0.75, min_score=65))).plain
    assert "you need 80% of the must-haves and a score of 70" in usual
    assert "you need 75% of the must-haves and a score of 65" in changed


def test_a_limit_that_is_no_whole_percentage_is_not_rounded() -> None:
    """Catches ``int(value * 100)``, which says 82% for 82.5% and 56% for 57%."""
    assert "82.5% of" in styled(deciding(Thresholds(generate_at=0.825))).plain
    assert "57% of" in styled(deciding(Thresholds(generate_at=0.57, skip_below=0.5))).plain


def test_the_sample_has_the_sections_of_the_template() -> None:
    """Catches a section added to the CV, renamed or moved, and the page still showing the
    old one."""
    template = (TEMPLATE_DIR / "cv.html.j2").read_text()
    assert sample_headings() == re.findall(r"<h2>(.*?)</h2>", template)


def test_the_samples_facts_are_the_ones_a_real_cv_prints(seeded_cache: Path) -> None:
    """Catches a sketch from memory: dates written another way, a heading in another order.
    Every line that is not prose is compared with the page made from the committed example."""
    session = make_session(seeded_cache, opener=RecordingOpener())
    stored = session.deps.cvs.get(str(ready_job(session).plan_key))
    assert stored is not None and stored.content is not None
    page = assemble(session.profile, stored.content).split("</style>")[1]
    prose = r'data-budget="(?!hobbies)'
    printed = [
        " ".join(html.unescape(re.sub(r"<[^>]+>", "", text)).split())
        for attributes, text in re.findall(r"<(?:p|h2|li)([^>]*)>(.*?)</(?:p|h2|li)>", page, re.S)
        if not re.search(prose, attributes)
    ]
    shown = [inside(line) for line in SAMPLE[1:-1]]
    assert [line for line in shown if line and not line.endswith("…")] == printed


def test_every_sample_line_has_one_width() -> None:
    """Catches a line edited by hand that pushes the box's right side out."""
    assert len({len(line) for line in SAMPLE}) == 1


def test_the_steps_are_the_tabs_in_order() -> None:
    """Catches a tab moved or renamed while the page sends the reader to the old number."""
    named = [styled(name).plain for name, _ in steps()]
    assert named == [f"{tab.number} {tab.label}" for tab in Tab if tab is not Tab.INFO]


def test_the_answer_about_data_names_the_real_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Catches ``~/LazyApply`` typed into the text: with the home moved, it names a folder
    that does not hold the user's data."""
    monkeypatch.setenv("LAZYAPPLY_HOME", str(tmp_path / "elsewhere"))
    answers = " ".join(styled(answer).plain for _, answer in questions())
    assert f"In {home_dir()} on this computer." in answers


def test_every_change_review_offers_is_explained() -> None:
    """Catches a move added or renamed in Review while the page keeps the old list."""
    named = [styled(name).plain.lower() for name, _ in changes()]
    assert named == [move_label(move) for move in MOVE_KEYS]
