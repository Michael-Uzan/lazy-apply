"""The one theme, "aurora": the palette the owner chose after the spike.

Values verbatim from the spec. Textual's own roles (primary, background,
panel...) take the nearest colour, and every spec role is also a ``$c-<role>``
CSS variable, so a screen names the role it means ("company", "dates") rather
than a hex value or a Textual role that happens to share it.
"""

from __future__ import annotations

from rich.text import Text
from textual.theme import Theme

PALETTE: dict[str, str] = {
    "background": "#0c0f13",
    "side-panel": "#10141a",
    "bars": "#1a2029",
    "text": "#dfe7ef",
    "muted": "#5f6b7a",
    "placeholder": "#3f4956",
    "selection": "#1d2a38",
    "accent": "#4fd6e8",
    "company": "#a6e05a",
    "role": "#b28dff",
    "dates": "#ffb454",
    "bullet": "#ff6ac1",
    "link": "#6cb6ff",
    "fit": "#a6e05a",
    "warning": "#ffb454",
    "move-shorter": "#4fd6e8",
    "move-emphasize": "#ffb454",
    "move-different-example": "#a6e05a",
    "move-regenerate": "#b28dff",
    "move-drop": "#ff5c7a",
    "move-promote": "#6cb6ff",
    "move-omit": "#ff8fb1",
}
"""Spec role -> colour. Rich markup in a widget reads these by role too.

``placeholder`` is dimmer than ``muted``: an example in an empty box must not read as typed text."""

AURORA = Theme(
    name="aurora",
    primary=PALETTE["accent"],
    secondary=PALETTE["role"],
    accent=PALETTE["accent"],
    warning=PALETTE["warning"],
    error=PALETTE["move-drop"],
    success=PALETTE["fit"],
    foreground=PALETTE["text"],
    background=PALETTE["background"],
    surface=PALETTE["background"],
    panel=PALETTE["side-panel"],
    dark=True,
    variables={
        **{f"c-{role}": colour for role, colour in PALETTE.items()},
        "link-color": PALETTE["background"],
        "link-background": PALETTE["accent"],
        "link-style": "bold",
        "link-color-hover": PALETTE["background"],
        "link-background-hover": PALETTE["text"],
        "link-style-hover": "bold",
    },
)


def styled(markup: str) -> Text:
    """Markup whose untrusted parts went through ``rich.markup.escape``, ready
    for a widget.

    Always through here, never the string itself: a Textual widget parses a
    string with its own markup, which also reads tags Rich's ``escape`` leaves
    alone. "[Remote]" in a posting vanished, "[A=[b]" closed the app, and
    "[R @click=...]" would have become a live action.
    """
    return Text.from_markup(markup, emoji=False)
