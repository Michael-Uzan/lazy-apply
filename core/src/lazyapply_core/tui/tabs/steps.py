"""Which steps are finished, and everything that follows from it.

One answer, read by all: the bar's marks, the dashboard's message, the tab the app opens on and
whether the queue may run. They were three separate "is there evidence?" checks once, and each new
condition would have had to be added to every one of them.

What counts is what the running session holds, never what is typed or lies on disk: a tick means
the next posting will use it.

Evidence is the one with more than two answers. A story is used only once it is searchable, which
needs Voyage, so a user can have written a story and still have none in use. Saying "no story yet"
to them would be false. With no key at all the story still counts, because Settings carries the
cross and one missing key must not look like two missing steps.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from lazyapply_core.domain import Job, JobState
from lazyapply_core.tui.tabs.names import Tab

if TYPE_CHECKING:
    from lazyapply_core.tui.session import Session

NOT_LOADED = "press ctrl+r on Evidence to load them"
"""What to do when stories are saved and nothing said why they are not in use."""


@dataclass(frozen=True)
class Step:
    tab: Tab
    done: bool

    text: str
    """What the bar says under the name."""

    todo: str
    """What to do to finish it; empty when it is finished."""


def steps(session: Session) -> tuple[Step, Step, Step]:
    """The three steps, in the order of ``STEPS``."""
    return _settings(session), _facts(session), _evidence(session)


def ready(session: Session) -> bool:
    """Whether every step is finished, so a posting can be pasted."""
    return all(step.done for step in steps(session))


def opening_tab(session: Session) -> Tab:
    """Where the app opens: Info for a user who has begun nothing, else the first unfinished
    step, else the dashboard. A key alone is not a beginning: it says nothing about the user."""
    settings, facts, evidence = steps(session)
    if not facts.done and not evidence.done:
        return Tab.INFO
    unfinished = (step.tab for step in (settings, facts, evidence) if not step.done)

    return next(unfinished, Tab.DASHBOARD)


def hold_reason(session: Session) -> str | None:
    """Why the queue must wait, or ``None``. Never for missing facts: those stop a new posting,
    not one already queued."""
    settings, _, evidence = steps(session)
    if not settings.done:
        return f"{settings.todo} first: press {Tab.SETTINGS.number}"
    if evidence.done:
        return None
    if session.saved_stories:
        return f"your stories are saved, not in use yet: press {Tab.EVIDENCE.number}"

    return f"{evidence.todo} first: press {Tab.EVIDENCE.number}"


def dashboard_text(session: Session, jobs: Sequence[Job], *, paused: bool) -> str:
    """The dashboard's line in the bar. "Ready" is the state ``ready``: it waits for a review."""
    unfinished = next((step for step in steps(session) if not step.done), None)
    if unfinished is not None:
        return f"finish step {unfinished.tab.number}"
    if paused:
        return "paused"
    if not jobs:
        return "no postings yet"
    counts = (
        (sum(job.state is JobState.RUNNING for job in jobs), "running"),
        (sum(job.state is JobState.READY for job in jobs), "ready"),
    )
    said = ", ".join(f"{count} {word}" for count, word in counts if count)

    return said or "nothing waiting"


def _settings(session: Session) -> Step:
    needs = session.needs
    has_claude = needs.anthropic_key if needs.uses_api else needs.claude
    if not needs.voyage_key:
        return Step(Tab.SETTINGS, False, "no Voyage key", "add your Voyage key")
    if has_claude:
        return Step(Tab.SETTINGS, True, "all set", "")
    if needs.uses_api:
        return Step(Tab.SETTINGS, False, "no Anthropic key", "add your Anthropic key")

    return Step(Tab.SETTINGS, False, "no claude", "install Claude Code")


def _facts(session: Session) -> Step:
    """One job or one degree. ``init`` writes a profile that loads and has neither."""
    counts = (
        (len(session.profile.positions), "job", "jobs"),
        (len(session.profile.education), "degree", "degrees"),
    )
    said = ", ".join(_counted(count, one, many) for count, one, many in counts if count)
    if said:
        return Step(Tab.FACTS, True, said, "")
    missing = "add a job or degree"

    return Step(Tab.FACTS, False, missing, missing)


def _evidence(session: Session) -> Step:
    in_use, saved = len(session.evidence), session.saved_stories
    if in_use:
        return Step(Tab.EVIDENCE, True, _counted(in_use, "story", "stories"), "")
    if not saved:
        return Step(Tab.EVIDENCE, False, "no story yet", "write one story")
    if not session.waiting and not session.needs.voyage_key:
        return Step(Tab.EVIDENCE, True, _counted(saved, "story", "stories"), "")

    return Step(Tab.EVIDENCE, False, "saved, not in use yet", session.waiting or NOT_LOADED)


def _counted(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"
