"""The review screen's two newest keys: promote a link-line name, omit a phrase."""

from __future__ import annotations

import shutil
from pathlib import Path

from lazyapply_core.domain import Move, Revision, TargetKind
from lazyapply_core.service import TargetMoves
from lazyapply_core.tui.review.rows import RowKind
from lazyapply_core.tui.review.terms import TermPicker
from review_fixtures import Harness
from service_fixtures import _PROJECT, EXAMPLE
from tui_fixtures import drive

EXTRAS = ("Vector Search CLI", "Budget App", "Chess Clock", "Alpha Tool", "Beta Tool", "Gamma Tool")


def crowded_harness(cache: Path) -> Harness:
    """The example plus extra projects, so some are left on the link line."""
    data = cache / "data"
    shutil.copytree(EXAMPLE, data)
    for name in EXTRAS:
        slug = name.lower().replace(" ", "-")
        (data / "evidence" / f"{slug}.md").write_text(_PROJECT.format(name=name, slug=slug))

    return Harness(cache, data=data)


def _linked_row(harness: Harness):
    return next(
        row
        for row in harness.screen.rows
        if row.kind is RowKind.PROJECT and "link line" in row.detail
    )


def test_pressing_promote_on_a_link_line_row_revises_with_promote(tmp_path: Path) -> None:
    """Catches a link-line name that cannot be selected (one row for the whole
    line) or a key that reaches the reviser with the wrong move or target."""
    harness = crowded_harness(tmp_path)
    sent: list[Revision] = []
    harness.app.reviser.start = lambda key, revision: sent.append(revision) or True  # type: ignore[method-assign]

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            harness.screen.select(_linked_row(harness).spec)
            await pilot.press("P")
            await pilot.pause()

    drive(scenario)

    assert [r.move for r in sent] == [Move.PROMOTE]
    assert sent[0].target.kind is TargetKind.PROJECT


def test_pressing_omit_opens_the_picker_with_the_phrases(seeded_cache: Path) -> None:
    """Catches an omit key that sends a free-text move: the picker must list
    exactly the phrases the service offered, and nothing is revised yet."""
    harness = Harness(seeded_cache)
    sent: list[Revision] = []
    harness.app.reviser.start = lambda key, revision: sent.append(revision) or True  # type: ignore[method-assign]

    async def scenario() -> None:
        async with harness.app.run_test() as pilot:
            await harness.app.push_screen(harness.screen)
            moves = harness.screen._moves
            summary = next(t for t in moves.targets if t.target.kind is TargetKind.SUMMARY)
            offered = TargetMoves(
                target=summary.target,
                label=summary.label,
                moves=(Move.OMIT,),
                terms=None,
                phrases=("Redis", "Kafka"),
            )
            harness.screen._moves = moves.model_copy(update={"targets": (offered,)})
            harness.screen.select("summary")
            await pilot.press("O")
            await pilot.pause()
            picker = harness.app.screen
            assert isinstance(picker, TermPicker)
            assert picker._terms == ("Redis", "Kafka")
            await pilot.press("enter")
            await pilot.pause()

    drive(scenario)

    assert [(r.move, r.term) for r in sent] == [(Move.OMIT, "Redis")]
