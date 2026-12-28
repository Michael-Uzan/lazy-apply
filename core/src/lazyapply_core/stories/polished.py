"""Whose words a story's paragraph is, and the two moves between them.

A story's paragraph is first the owner's answers joined up. A polish puts a model's draft in
its place, and from then on the paragraph no longer follows from the answers, so the file has
to say so: without that, the next save from the form would render the answers again and
silently throw the draft away. The alternative was a plain ``polished: yes``. It cannot tell a
draft that still holds from one written before an answer changed, so the block keeps the hash
of the answers the draft was accepted for (``words.answers_hash``).

A paragraph edited outside lazyapply is the owner's own again, whatever the block says: the
edit is the truth and is never reverted. Nothing here calls a model or touches a file.
"""

from __future__ import annotations

import dataclasses
from typing import Literal

from lazyapply_core.ingest.words import answers_hash
from lazyapply_core.stories.file import Story, hand_edited, stamped
from lazyapply_core.stories.templates import StoryTemplate, render

PolishState = Literal["own", "polished", "changed"]
"""``own``: the owner's words. ``polished``: an accepted draft of the answers as they are.
``changed``: an accepted draft, with an answer changed since."""


def polish_state(story: Story) -> PolishState:
    """Which of the three ``story`` is; a hand-edited one is ``own``."""
    if story.words is None or not story.words.polished or hand_edited(story):
        return "own"

    current = story.words.polished == answers_hash(story.words.fields)

    return "polished" if current else "changed"


def accept(story: Story, paragraph: str, tags: tuple[str, ...]) -> Story:
    """``story`` holding the accepted draft, marked as polished from its present answers.

    Raises:
        ValueError: the story has no answers for a draft to have been made from.
    """
    if story.words is None:
        raise ValueError(f"{story.title!r} has no answers to be polished from")

    words = dataclasses.replace(story.words, polished=answers_hash(story.words.fields))
    drafted = dataclasses.replace(story, paragraph=paragraph, tags=tags, words=words)

    return stamped(drafted)


def own_words(story: Story, template: StoryTemplate) -> Story:
    """``story`` with the paragraph and tags its answers make, and no polish.

    Raises:
        ValueError: the story has no answers to make them from.
    """
    if story.words is None:
        raise ValueError(f"{story.title!r} has no answers to go back to")

    paragraph, tags = render(template, story.words.fields)
    words = dataclasses.replace(story.words, polished="")
    plain = dataclasses.replace(story, paragraph=paragraph, tags=tags, words=words)

    return stamped(plain)
