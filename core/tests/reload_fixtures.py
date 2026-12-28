"""Builders shared by the reload tests: a copy of the example, the fake embedder's counter, a
background that records instead of threading, and one wait for the app. Bare-name import."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from dashboard_fixtures import Harness
from service_fixtures import EXAMPLE


def copy_of_example(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)

    return data


def embedded(harness: Harness) -> int:
    inner: Any = harness.session.deps.embedder._inner  # type: ignore[attr-defined]  # a test reads the fake's counter

    return int(inner.calls)


class FakeBackground:
    """Records what would have run, and runs it only when the test says so."""

    def __init__(self) -> None:
        self.waiting: list[Any] = []
        self.posted: list[Any] = []

    def run(self, work: Any) -> None:
        self.waiting.append(work)

    def post(self, message: Any) -> None:
        self.posted.append(message)


async def wait_for(pilot: Any, done: Callable[[], bool], what: str, tries: int = 200) -> None:
    """Pause until ``done()``; say what never happened rather than passing on a timeout."""
    for _ in range(tries):
        await pilot.pause(0.02)
        if done():
            return
    raise AssertionError(f"timed out waiting for: {what}")
