"""A line's links, opened by ``enter`` or a click.

They had the keys ``1`` to ``9`` once, and the digits are the tabs' now. A line rarely has more
than one link, so ``enter`` opens it; the contact line has several, and then the picker asks.

A choice shows the address beside the label because the label alone may not tell two links apart:
nothing stops a profile from having two called ``GitHub``.
"""

from __future__ import annotations

from collections.abc import Sequence

from textual.screen import Screen

from lazyapply_core.domain import Link
from lazyapply_core.tui.review.terms import TermPicker
from lazyapply_core.tui.session import Opener


def open_link(screen: Screen[None], links: Sequence[Link], opener: Opener) -> None:
    """Open the only link, or ask which of several. A line with none does nothing."""
    if len(links) == 1:
        opener.url(str(links[0].url))
        return
    if not links:
        return
    by_text = {f"{link.label}  {link.url}": str(link.url) for link in links}

    def chosen(text: str | None) -> None:
        if text is not None:
            opener.url(by_text[text])

    screen.app.push_screen(TermPicker(tuple(by_text), "open which link"), chosen)
