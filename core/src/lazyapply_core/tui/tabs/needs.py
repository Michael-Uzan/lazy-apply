"""What the running clients lack: a key, or ``claude``.

Taken once, when the clients are built, and kept on the session. The settings screen rereads
``.env``, so asking the settings again would show a tick for a key the running clients do not
have, and the first posting would then fail. ``claude`` is different: it is looked up on the PATH
at every call, so finding it later is enough and ``rechecked`` may turn it true.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from lazyapply_core.checks import claude_check
from lazyapply_core.config import Settings


@dataclass(frozen=True)
class Needs:
    """True means there: the defaults lack nothing."""

    voyage_key: bool = True
    anthropic_key: bool = True
    claude: bool = True

    uses_api: bool = False
    """Whether Claude is called with the Anthropic key, and so without ``claude``."""


ALL_THERE = Needs()
"""Nothing is lacking: the fakes, and a session built with every client."""


def needs_of(settings: Settings, *, fake: bool) -> Needs:
    """What clients built from ``settings`` now would lack. The fakes call nothing, so they
    lack nothing."""
    if fake:
        return ALL_THERE

    return Needs(
        voyage_key=bool(settings.voyage_api_key.strip()),
        anthropic_key=bool(settings.anthropic_api_key.strip()),
        claude=claude_check().ok,
        uses_api=settings.model_backend == "api",
    )


def rechecked(needs: Needs) -> Needs:
    """``needs`` with ``claude`` looked for again. Never a key: that takes a restart."""
    return replace(needs, claude=claude_check().ok)
