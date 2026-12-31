"""The story being worked on in Evidence, and whether a Facts save would pull it away.

A job's facts are written in its evidence files too, so a Facts save may rewrite or delete them.
While facts and evidence were one screen's tabs that was seen at once; now a story can be half
typed, or a polish open, on a tab that does not show. Its file would change under it, its own save
would be refused as changed outside, and the way on from there drops the typing. So the Facts save
is the one that waits: nothing on Facts is lost by waiting.

A new story has no file to compare yet. What it has is the job it was started for, whose name,
title and dates it will be filed with, so any change to that job counts.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from lazyapply_core.domain import Profile
from lazyapply_core.stories.sync import SyncPlan, position_moves

NEW_STORY = "the new story"
"""What a sentence calls a story that is not in a file yet."""

REFUSED = "finish or leave {what} on Evidence first"


@dataclass(frozen=True)
class OpenStory:
    path: Path
    """The file it is in, or will be."""

    title: str | None
    """As its file has it; ``None`` for a new story."""

    company: str | None
    """The job a new story is for. ``None`` for a project, and for a story in a file, which
    the plan names."""


def named(title: str | None) -> str:
    """How a sentence names a story."""
    return f'"{title}"' if title else NEW_STORY


def touches(
    story: OpenStory,
    plan: SyncPlan,
    old: Profile,
    new: Profile,
    origins: Sequence[int | None],
) -> bool:
    """Whether saving ``new`` would change or delete what ``story`` hangs from."""
    planned = {path for path, _ in plan.rewrites} | set(plan.orphaned)
    if story.path in planned:
        return True

    return story.company is not None and position_moves(story.company, old, new, origins)
