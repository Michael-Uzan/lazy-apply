"""What one polish call is about: one story, in the owner's words.

It holds no posting and no other story, on purpose. A polished paragraph becomes evidence that
CV bullets cite, so anything the model could read here it could also write there, with a
citation behind it. ``sources`` is what ``check`` holds a draft to: the title and the answers.
``job_title`` is kept apart because it says how senior the owner was, not what this story did.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from lazyapply_core.stories.templates import StoryTemplate


class PolishRequest(BaseModel):
    """One story to polish, with what earlier rounds declined and failed."""

    model_config = ConfigDict(frozen=True)

    template: StoryTemplate
    title: str
    answers: dict[str, str]
    job_title: str | None
    declined: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()

    def sources(self) -> tuple[str, ...]:
        """Everything the owner said about this story."""
        return (self.title, *self.answers.values())
