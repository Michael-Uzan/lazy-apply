"""Builders for starting the app for real: a scratch profile, the real clients and a stand-in for
the one call Voyage answers. Nothing here is ``--fake``, because what is tested is what the real
clients do with no key. Imported by bare module name."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from lazyapply_core import checks
from lazyapply_core.config import Settings, load_settings
from lazyapply_core.embed.base import EmbeddingError, Vector
from lazyapply_core.embed.voyage import VoyageEmbedder
from lazyapply_core.telemetry import Run
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.start import start_session
from tui_fixtures import RecordingOpener

KEY = "pa-made-up-key-1234567890"
OFFLINE = "voyage-4-lite: cannot reach api.voyageai.com"


class Voyage:
    """Answers for the provider: vectors, or a failure while ``down`` holds a reason."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.down = ""
        self.calls = 0

        def embed(embedder: VoyageEmbedder, texts: Sequence[str]) -> tuple[Vector, ...]:
            self.calls += 1
            if self.down:
                raise EmbeddingError(self.down)
            one = (1.0, *([0.0] * (embedder.dimensions - 1)))

            return tuple(one for _ in texts)

        monkeypatch.setattr(VoyageEmbedder, "embed_documents", embed)


class Machine:
    """The environment a start reads: keys, the backend, and whether ``claude`` is installed."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._monkeypatch = monkeypatch
        for name in ("VOYAGE_API_KEY", "ANTHROPIC_API_KEY", "MODEL_BACKEND"):
            monkeypatch.delenv(name, raising=False)
        self.has_claude(True)

    def key(self, value: str = KEY) -> None:
        self._monkeypatch.setenv("VOYAGE_API_KEY", value)

    def no_key(self) -> None:
        self._monkeypatch.delenv("VOYAGE_API_KEY", raising=False)

    def api_mode(self) -> None:
        self._monkeypatch.setenv("MODEL_BACKEND", "api")

    def has_claude(self, there: bool) -> None:
        found = "/usr/local/bin/claude" if there else None
        self._monkeypatch.setattr(checks.shutil, "which", lambda name: found)


def start(settings: Settings, opener: RecordingOpener | None = None) -> Session:
    return start_session(
        settings, fake=False, run=Run.off(), top_k=5, opener=opener or RecordingOpener()
    )


def started(data: Path, cache: Path) -> tuple[LazyApplyApp, Session]:
    """The app as ``lazyapply tui`` builds it, over ``data``."""
    session = start(load_settings(data, cache))

    return LazyApplyApp(session), session


def said(app: LazyApplyApp) -> list[str]:
    return [note.message for note in app._notifications]


def everything_shown(app: LazyApplyApp) -> str:
    """Every text on every tab that was opened, and every notice."""
    from textual.widgets import Input, Static, TextArea

    parts: list[Any] = [*said(app)]
    for screen in app.screens():
        parts += [str(each.render()) for each in screen.query(Static)]
        parts += [each.value for each in screen.query(Input)]
        parts += [each.text for each in screen.query(TextArea)]

    return "\n".join(parts)
