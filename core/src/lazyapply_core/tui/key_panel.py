"""What is missing before anything can run, and how to get it, over the settings.

It shows only while something is missing, so an owner who has everything never sees it. The four
steps for the Voyage key are here because it is the one thing a new user cannot guess; ``claude``
and the Anthropic key have a sentence of their own in ``checks.py``, the one ``init`` prints.

The panel never shows a key, never asks for one and never writes one: a field for it here would
put a secret on the screen and into whatever records the screen. The user pastes it into the
file. The running clients were built before that, so a key found since asks for a restart, and
the bar keeps its cross until then.
"""

from __future__ import annotations

from rich.markup import escape
from textual.widgets import Static

from lazyapply_core.checks import NO_CLAUDE, key_missing
from lazyapply_core.home import env_file, shown
from lazyapply_core.tui.tabs.needs import Needs
from lazyapply_core.tui.theme import PALETTE, styled

VOYAGE_URL = "https://dashboard.voyageai.com"
"""Where a key is made."""

GUIDE_URL = "https://github.com/Michael-Uzan/lazy-apply/blob/main/docs/voyage-key.md"
"""The same steps with pictures, which a terminal cannot show well."""

_FOUND = "Key found in .env. Quit with q and start lazyapply again to use it."


class KeyPanel(Static):
    DEFAULT_CSS = """
    KeyPanel {
        height: auto; padding: 1 2; margin-bottom: 1; background: $c-side-panel; display: none;
    }
    KeyPanel.missing { display: block; }
    """

    says_something = False
    """True while anything is missing."""

    offers_pages = False
    """True while the steps for the Voyage key show, and with them ``w`` and ``g``."""

    def show(self, needs: Needs, *, now: Needs) -> None:
        """Say what the running clients lack (``needs``), or nothing. ``now`` is what clients
        built from the files at this moment would lack."""
        self.offers_pages = not needs.voyage_key and not now.voyage_key
        parts = _parts(needs, now)
        self.says_something = bool(parts)
        self.set_class(self.says_something, "missing")
        self.update(styled("\n\n".join(parts)))


def _parts(needs: Needs, now: Needs) -> list[str]:
    parts: list[str] = []
    found = False
    if not needs.voyage_key:
        found = now.voyage_key
        if not found:
            parts.append(_steps())
    if needs.uses_api and not needs.anthropic_key:
        found = found or now.anthropic_key
        if not now.anthropic_key:
            parts.append(_missing(key_missing("ANTHROPIC_API_KEY")))
    if not needs.uses_api and not needs.claude:
        parts.append(_missing(NO_CLAUDE))
    if found:
        parts.append(_missing(_FOUND))

    return parts


def _missing(text: str) -> str:
    return f"[{PALETTE['move-drop']}]✗[/] {escape(text)}"


def key_steps() -> tuple[str, ...]:
    """How to get the Voyage key, one step each. Info shows the same ones."""
    return (
        "Sign up or log in at dashboard.voyageai.com",
        'Open API keys and press "Create new secret key"',
        f"Paste the key into {shown(env_file())} after VOYAGE_API_KEY=",
        "Quit with q and start lazyapply again",
    )


def guide_link(action: str) -> str:
    """The way to the picture guide, as a bright line that also answers a click. ``action`` is
    the screen's own, the one its ``g`` runs. A grey "g" in the text was not seen.
    The colours are the theme's, which draws every link over the ones a text asks for."""
    text = " Press g or click here: the key guide, with pictures ↗ "

    return f"[@click=screen.{action}]{text}[/]"


def _steps() -> str:
    head = "Voyage key missing. It lets Lazy Apply search your stories by meaning."
    accent = PALETTE["accent"]
    first, *others = (
        f"  {number}  {escape(step)}" for number, step in enumerate(key_steps(), start=1)
    )

    return "\n".join(
        (
            _missing(head),
            "",
            f"{first}            [b {accent}]w[/] opens it",
            *others,
            "",
            f"  {guide_link('page(False)')}",
        )
    )
