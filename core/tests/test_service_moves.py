"""The menu's two newest moves: PROMOTE on the link line, OMIT on the summary."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from lazyapply_core.compose.cache import TitleCache
from lazyapply_core.domain import Move, TargetKind
from lazyapply_core.service import TargetMoves
from test_revise_promote import LAZY, Crowded


@pytest.fixture
def crowded(tmp_path: Path) -> Crowded:
    return Crowded(tmp_path)


def _projects(crowded: Crowded) -> list[TargetMoves]:
    return [t for t in crowded.moves().targets if t.target.kind is TargetKind.PROJECT]


def test_promote_is_offered_only_for_link_line_projects_with_evidence(crowded: Crowded) -> None:
    """Catches a menu that offers PROMOTE on every project, or on none: the
    link-line names are the only projects the move can act on."""
    page = crowded.page()
    linked = {entry.label for entry in page.more_projects}
    assert linked

    offered = {t.label for t in _projects(crowded) if Move.PROMOTE in t.moves}

    assert offered == linked
    assert all(t.moves == (Move.PROMOTE,) for t in _projects(crowded) if t.label in linked)


def test_a_project_on_the_page_is_offered_drop_not_promote(crowded: Crowded) -> None:
    """Catches a menu that lets a full entry be promoted: the service refuses
    it as already a full entry."""
    full = {entry.label for entry in crowded.page().projects}

    for item in _projects(crowded):
        if item.label in full:
            assert Move.PROMOTE not in item.moves


def test_every_offered_promote_is_accepted(crowded: Crowded) -> None:
    """Catches a menu and a service that disagree about which names are
    promotable (ambiguous labels, missing evidence)."""
    target = next(t for t in _projects(crowded) if t.label == "Lazy Apply")
    assert target.target.position_id == LAZY

    revised = crowded.revise(crowded.promote(LAZY))

    assert "Lazy Apply" in [entry.label for entry in revised.content.projects]


def test_omit_is_offered_only_when_the_summary_names_a_phrase(
    crowded: Crowded, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches an OMIT offered with nothing to omit, and a picker with no list
    to show: the phrases ride on the target."""
    monkeypatch.setattr("lazyapply_core.service.moves.omit_phrases", lambda *a, **k: ())
    bare = next(t for t in crowded.moves().targets if t.target.kind is TargetKind.SUMMARY)
    assert Move.OMIT not in bare.moves
    assert bare.phrases == ()

    monkeypatch.setattr("lazyapply_core.service.moves.omit_phrases", lambda *a, **k: ("Redis",))
    named = next(t for t in crowded.moves().targets if t.target.kind is TargetKind.SUMMARY)
    assert Move.OMIT in named.moves
    assert named.phrases == ("Redis",)


def test_the_menu_asks_no_model_for_the_opening(
    crowded: Crowded, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a menu that falls back to a model call when the title cache is
    empty: it is drawn after every revision, and must stay free."""
    crowded.deps = dataclasses.replace(crowded.deps, titles=TitleCache(tmp_path / "empty"))

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the menu asked a model")

    monkeypatch.setattr(crowded.deps.composer, "pick_title", refuse, raising=False)

    menu = crowded.moves()

    summary = next(t for t in menu.targets if t.target.kind is TargetKind.SUMMARY)
    assert Move.OMIT not in summary.moves
