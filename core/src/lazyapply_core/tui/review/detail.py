"""The side panel for the selected row, as Rich markup.

Pure, so what the panel promises is tested without a screen. Everything it
lists comes from ``Moves``: the moves offered on this row (and the ones that
are not, struck through, so the owner learns the menu), the terms
``emphasize`` may use and the ones it may not with the service's reason, and
any suggestion code made for this row -- with its term, since "emphasize"
alone does not say which chip.
"""

from __future__ import annotations

from collections.abc import Mapping

from rich.markup import escape

from lazyapply_core.domain import Move
from lazyapply_core.service import Moves, TargetMoves
from lazyapply_core.tui.review.rows import Row, RowKind
from lazyapply_core.tui.theme import PALETTE

MOVE_KEYS: dict[Move, str] = {
    Move.SHORTER: "s",
    Move.EMPHASIZE: "e",
    Move.DIFFERENT_EXAMPLE: "d",
    Move.REGENERATE: "r",
    Move.DROP: "x",
    Move.PROMOTE: "P",
    Move.OMIT: "O",
}
"""Move -> its key, in menu order. One table for the panel and the bindings.

``P`` and ``O`` are capitals because ``p`` exports and ``o`` opens the PDF."""

MOVE_COLOURS: dict[Move, str] = {
    move: PALETTE[f"move-{move.value.replace('_', '-')}"] for move in MOVE_KEYS
}

CHIP_COLOURS = ("accent", "company", "role", "dates", "bullet", "link")
"""Palette roles emphasis chips cycle through, so neighbours differ."""


def move_label(move: Move) -> str:
    """``different_example`` -> ``different example``."""
    return move.value.replace("_", " ")


def detail_markup(row: Row, moves: Moves, requirements: Mapping[str, str] | None = None) -> str:
    """The panel for ``row``. ``requirements`` maps ids to text for "answers"."""
    accent, muted = PALETTE["accent"], PALETTE["muted"]
    lines = [
        f"[b {accent}]{row.kind.value.upper()}[/]  [{muted}]{escape(row.spec or row.section)}[/]"
    ]
    lines += ["", escape(_full_text(row))]
    if row.kind is RowKind.FACT:
        lines += ["", f"[{muted}]from your profile — edit profile.json[/]"]
    if row.answers:
        said = (requirements or {}).get(row.answers, row.answers)
        lines += ["", f"[{muted}]answers[/] {escape(said)}"]
    if row.cites:
        lines.append(f"[{muted}]cites[/]   {escape(', '.join(row.cites))}")
    if row.rank is not None:
        lines.append(f"[{muted}]rank[/]    {row.rank}")
    if row.links:
        title = "LINK (enter opens)" if len(row.links) == 1 else "LINKS (enter asks which)"
        lines += ["", _heading(title)]
        lines += [f"[{PALETTE['link']}]{escape(link.label)}[/]" for link in row.links]
    target = _target(row, moves)
    if target is not None:
        lines += ["", _heading("MOVES"), _moves_line(target)]
        lines += _terms(target)
        lines += _phrases(target)
    lines += _suggestions(row, moves)

    return "\n".join(lines)


def _full_text(row: Row) -> str:
    parts = [row.text, row.period, row.detail]

    return " · ".join(part for part in parts if part)


def _heading(text: str) -> str:
    return f"[b {PALETTE['accent']}]▍{text}[/]"


def _target(row: Row, moves: Moves) -> TargetMoves | None:
    found = (item for item in moves.targets if row.spec and item.target.spec() == row.spec)

    return next(found, None)


def _moves_line(target: TargetMoves) -> str:
    parts = []
    for move, key in MOVE_KEYS.items():
        label = f"{key}  {move_label(move)}"
        offered = move in target.moves
        parts.append(
            f"[{MOVE_COLOURS[move]}]{label}[/]" if offered else f"[s {PALETTE['muted']}]{label}[/]"
        )

    return "\n".join(parts)


def _terms(target: TargetMoves) -> list[str]:
    if target.terms is None or Move.EMPHASIZE not in target.moves:
        return []
    chips = [
        f"[{PALETTE[CHIP_COLOURS[i % len(CHIP_COLOURS)]]}]{escape(term)}[/]"
        for i, term in enumerate(target.terms.allowed)
    ]
    lines = ["", _heading("EMPHASIZE WITH"), "  ".join(chips)]
    lines += [
        f"[{PALETTE['muted']}]can't use {escape(greyed.term)} — {escape(greyed.reason)}[/]"
        for greyed in target.terms.greyed
    ]

    return lines


def _phrases(target: TargetMoves) -> list[str]:
    if Move.OMIT not in target.moves:
        return []
    names = "  ".join(f"[{PALETTE['move-omit']}]{escape(phrase)}[/]" for phrase in target.phrases)

    return ["", _heading("OMIT"), names]


def _suggestions(row: Row, moves: Moves) -> list[str]:
    mine = [s for s in moves.suggestions if row.spec and s.revision.target.spec() == row.spec]
    lines: list[str] = []
    for suggestion in mine:
        move = suggestion.revision.move
        term = f" {escape(suggestion.revision.term)}" if suggestion.revision.term else ""
        badge = f"[b {PALETTE['warning']}]★ SUGGESTED[/]"
        lines += [
            "",
            f"{badge}  [{MOVE_COLOURS[move]}]{move_label(move)}{term}[/]",
            f"[{PALETTE['muted']}]{escape(suggestion.reason)}[/]",
        ]

    return lines
