"""Builders for the TUI tests: a session over the example and the fakes.

Pilot scenarios are ``async``; ``drive`` runs one from a plain test with
``asyncio.run``, so the suite needs no async plugin for pytest.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

from lazyapply_core.config import load_settings
from lazyapply_core.ingest.loader import load_evidence_if_any
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.jobs.store import JobStore
from lazyapply_core.service import build_deps
from lazyapply_core.telemetry import Run
from lazyapply_core.tui.session import Session
from service_fixtures import EXAMPLE


class RecordingOpener:
    """Records what would have been opened, and opens nothing."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def open(self, path: Path) -> None:
        self.calls.append(("open", str(path)))

    def reveal(self, path: Path) -> None:
        self.calls.append(("reveal", str(path)))

    def url(self, url: str) -> None:
        self.calls.append(("url", url))


def make_session(cache: Path, *, opener: RecordingOpener, data: Path = EXAMPLE) -> Session:
    """Fakes, the example profile, ``top_k=5``, and jobs and ``out/`` under ``cache``.

    ``cache`` should be ``seeded_cache``, so extraction returns the committed
    real requirements. ``data`` is the example unless a test adds to a copy.
    """
    settings = load_settings(data, cache)
    evidence = load_evidence_if_any(settings.evidence_dir)

    return Session(
        settings=settings,
        profile=load_profile(settings.profile_path),
        evidence=evidence,
        deps=build_deps(settings, fake=True, run=Run.off(), search=bool(evidence)),
        jobs=JobStore(cache / "jobs"),
        out_dir=cache / "out",
        top_k=5,
        opener=opener,
    )


def drive(scenario: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(scenario())
