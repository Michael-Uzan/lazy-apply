"""What the model is asked to return for one story.

Only what it can judge: the paragraph, the tags, and what is still vague. The field labels, the
order of the tags, the cap on questions and where an answer goes are code's, so there is no
field here for them. ``request.to_draft`` is where this stops being untrusted.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class AskedQuestion(BaseModel):
    field: str = Field(description="The key of the answer field this question would fill.")

    question: str = Field(description="One open question about something vague or missing.")

    example: str = Field(description="A short example of the kind of answer that would help.")


class PolishedStory(BaseModel):
    paragraph: str = Field(description="The story as one paragraph, from the answers alone.")

    tags: list[str] = Field(description="Short skill names, in words the owner used.")

    questions: list[AskedQuestion]
