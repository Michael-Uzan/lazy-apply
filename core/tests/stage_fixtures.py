"""One call through each of the four stages that ask Claude something.

Built with the real builders from real settings, so a test sees the model name and the error a
user would, whichever of the four jobs it is about.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from lazyapply_core.compose import build_composer
from lazyapply_core.config import Settings
from lazyapply_core.evaluate import build_evaluator
from lazyapply_core.models import ModelJob
from lazyapply_core.polish import build_polisher
from lazyapply_core.retrieve import build_extractor
from test_claude_evaluator import PACK
from test_claude_evaluator import PROFILE as JUDGED_PROFILE
from test_compose_brief import ROLE


class RaisingClient:
    """Records what it was asked and raises ``error``, as a backend that cannot answer does."""

    def __init__(self, error: Exception) -> None:
        self.messages = self
        self.calls: list[dict[str, Any]] = []
        self._error = error

    def parse(self, **asked: Any) -> Any:
        self.calls.append(asked)
        raise self._error


def ask_stage(job: ModelJob, client: Any, settings: Settings) -> None:
    """The one request ``job`` makes, through the stage its builder gives."""
    calls: dict[ModelJob, Callable[[], object]] = {
        ModelJob.READ: lambda: build_extractor(settings, client=client).extract("A posting."),
        ModelJob.JUDGE: lambda: build_evaluator(settings, client=client, cached=False).judge(
            PACK, JUDGED_PROFILE
        ),
        ModelJob.WRITE: lambda: build_composer(settings, client=client).pick_title(
            ROLE, ("Engineer", "Developer")
        ),
        ModelJob.POLISH: lambda: build_polisher(settings, client=client).polish("the brief"),
    }
    calls[job]()
