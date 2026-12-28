"""The polishing seam."""

from __future__ import annotations

from typing import Protocol

from lazyapply_core.polish.schema import PolishedStory


class PolishError(Exception):
    """A polish call failed, or returned nothing usable: a usage limit, a login, a refusal.

    One line for the screen. A draft that says too much is not this error; ``check`` reports it.
    """


class Polisher(Protocol):
    def polish(self, brief: str) -> PolishedStory:
        """A draft and questions for the story ``brief`` lays out.

        Raises:
            PolishError: there is no draft to show.
        """
