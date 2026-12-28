"""The two questions the evidence tab asks before something is lost: typing in the form, and a
story on disk.

Split from ``evidence_pane``, which keeps the form true to the files. Both of these are a yes or
no followed by the pane's own moves, and they took the pane past the size where it could still
be read in one go.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile.evidence_list import EvidenceList
from lazyapply_core.tui.profile.evidence_menu import entries
from lazyapply_core.tui.profile.evidence_writes import remove_story

if TYPE_CHECKING:
    from lazyapply_core.tui.profile.evidence_pane import EvidencePane

NEW_STORY = "the new story"
"""What a drop question calls a story that is not in a file yet."""


async def may_drop(pane: EvidencePane, then: Callable[[], Awaitable[None]]) -> None:
    """Run ``then`` now, or after the owner agrees to drop what is typed in the form."""
    tab = pane.tab
    if not tab.dirty():
        await then()
        return
    shown = tab.entry.title if tab.entry is not None else None
    what = f'"{shown}"' if shown else NEW_STORY
    question = f"drop your changes to {what}?"

    async def answered(yes: bool | None) -> None:
        if yes:
            await then()
        else:
            pane.refill()

    await pane.app.push_screen(Confirm(question), answered)


async def delete(pane: EvidencePane) -> None:
    """Ask, then remove the picked story (and its file, when it was the last)."""
    tab = pane.tab
    entry, story_file = tab.entry, tab.story_file
    if entry is None or entry.title is None or story_file is None:
        return
    last = len(story_file.stories) == 1
    tail = " and its file, the last story in it" if last else ""

    async def answered(yes: bool | None) -> None:
        if not yes:
            return
        refused = remove_story(entry, story_file)
        if refused is not None:
            # After the files: following an outside edit redraws the form and clears the line.
            await pane.check_files()
            pane.say(refused.message)
            return
        pane.say("")
        pane.query_one(EvidenceList).fill(entries(pane.directory, pane.profile()))
        await tab.show(None, None)
        pane.post_message(pane.Written("deleted"))

    await pane.app.push_screen(Confirm(f'delete "{entry.title}"{tail}?'), answered)
