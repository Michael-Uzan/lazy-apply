"""A help panel's markup, shared by the facts tab and the evidence tab.

Both panels are written as blocks split on a blank line with a heading on each block's first
line. It lives here, not in either tab, so neither depends on the other.
"""

from __future__ import annotations

from rich.markup import escape

from lazyapply_core.tui.theme import PALETTE


def help_markup(text: str) -> str:
    """A help panel's markup: blocks split on a blank line, the first line of each a heading."""
    blocks = []
    for paragraph in text.split("\n\n"):
        heading, _, rest = paragraph.partition("\n")
        blocks.append(f"[b {PALETTE['accent']}]{escape(heading)}[/]\n{escape(rest)}")

    return "\n\n".join(blocks)
