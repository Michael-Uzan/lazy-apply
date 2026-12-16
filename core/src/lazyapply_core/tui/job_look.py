"""How a job looks on the dashboard: one row, its status, the queue line.

Pure, like ``review/look.py``, so the wording is one table a test can read
without a terminal. The stage a running job is in comes from the queue, not
from the job record: it is live and never persisted (spec, "Jobs on disk").

"Doesn't fit" and "borderline" are told apart here already: a borderline
verdict says the gaps are arguable, and calling it a rejection would hide the
one posting worth a second look.
"""

from __future__ import annotations

from rich.markup import escape
from rich.table import Table
from rich.text import Text

from lazyapply_core.domain import Job, JobState, Mode, Stage, Verdict
from lazyapply_core.tui.theme import PALETTE

STAGE_LABELS: dict[Stage, str] = {
    Stage.EXTRACTING: "reading the posting",
    Stage.RETRIEVING: "finding evidence",
    Stage.JUDGING: "judging",
    Stage.PLANNING: "planning the CV",
    Stage.WRITING: "writing bullets",
    Stage.VERIFYING: "verifying",
    Stage.FITTING: "fitting the page",
    Stage.SAVING: "saving",
    Stage.EXPORTING: "exporting",
}
"""What the dashboard says a running job is doing."""

MODE_STYLES: dict[Mode, str] = {
    Mode.QUICK: f"bold {PALETTE['warning']}",
    Mode.DEEP: PALETTE["accent"],
}
"""Quick stands out: it is the one that writes to ``out/`` without a review."""


def headline(posting: str) -> str | None:
    """The posting's first non-blank line, spaces collapsed: how a job is
    named until extraction reads its title. A LinkedIn copy usually opens
    with the title, and whatever it opens with tells two postings apart."""
    lines = (" ".join(line.split()) for line in posting.splitlines())

    return next((line for line in lines if line), None)


def status_markup(job: Job, stage: Stage | None) -> str:
    """The status column: a mark, a colour and a few words."""
    if job.state is JobState.QUEUED:
        return f"[{PALETTE['muted']}]○ queued[/]"
    if job.state is JobState.RUNNING:
        doing = STAGE_LABELS[stage] if stage else "starting"
        return f"[{PALETTE['accent']}]◐ {doing}[/]"
    if job.state is JobState.READY:
        return f"[{PALETTE['accent']}]● ready to review[/]"
    if job.state is JobState.EXPORTED:
        return f"[{PALETTE['fit']}]✓ exported[/]"
    if job.state is JobState.FAILED:
        return f"[{PALETTE['move-drop']}]✕ failed[/]"

    return _not_fitting(job)


def _not_fitting(job: Job) -> str:
    gaps = len(job.gaps)
    count = f" · {gaps} gap{'s' if gaps != 1 else ''}" if gaps else ""
    if job.verdict == Verdict.BORDERLINE.value:
        return f"[{PALETTE['warning']}]◑ borderline{count}[/]"

    return f"[{PALETTE['muted']}]✕ doesn't fit{count}[/]"


def job_row(job: Job, stage: Stage | None, preview: str | None = None) -> Table:
    """One dashboard line: title, company, status, mode, paste time.

    ``preview`` (see ``headline``) stands in, greyed, until the title is known.
    """
    grid = Table.grid(padding=(0, 3), expand=True)  # expand: rows share column widths
    grid.add_column(ratio=3, no_wrap=True, overflow="ellipsis")
    grid.add_column(ratio=2, no_wrap=True, overflow="ellipsis")
    grid.add_column(width=26, no_wrap=True)
    grid.add_column(width=5)
    grid.add_column(width=5)
    # ↗ leads the title: a long title is cut at its end, so the mark always shows
    title = Text("↗ " if job.url else "  ", style=f"bold {PALETTE['link']}")
    if job.title:
        title.append(job.title, style=f"bold {PALETTE['role']}")
    else:
        title.append(preview or "(empty posting)", style=f"italic {PALETTE['muted']}")
    company = Text(job.company or "", style=PALETTE["company"])
    grid.add_row(
        title,
        company,
        Text.from_markup(status_markup(job, stage)),
        Text(job.mode.value, style=MODE_STYLES[job.mode]),
        Text(_clock(job.created_at), style=PALETTE["dates"]),
    )

    return grid


def queue_line(jobs: tuple[Job, ...], *, paused: bool) -> str:
    """The header's right side: ``queue: running 1 · waiting 2``."""
    running = sum(job.state is JobState.RUNNING for job in jobs)
    waiting = sum(job.state is JobState.QUEUED for job in jobs)
    if not running and not waiting:
        return f"[{PALETTE['muted']}]queue: empty[/]"
    state = f"[{PALETTE['warning']}]paused[/] · " if paused else ""

    return f"[{PALETTE['muted']}]queue:[/] {state}running {running} · waiting {waiting}"


def banner_markup(reason: str) -> str:
    return f"[b {PALETTE['warning']}]⏸ {escape(reason)}[/]   [{PALETTE['muted']}]p resume[/]"


def _clock(stamp: str) -> str:
    """``HH:MM`` from an ISO timestamp."""
    return stamp[11:16]
