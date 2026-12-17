"""How a fit result reads: Rich renderables from a job, no state.

Grouped by status, gaps first, because the owner opens this to learn what was
missing; what did match follows, with the evidence each judgment cites. A
citation is shown by its block's title, the words the owner wrote, and by its
id when that block is no longer on disk.
"""

from __future__ import annotations

from collections.abc import Mapping

from rich.console import Group, RenderableType
from rich.markup import escape
from rich.table import Table
from rich.text import Text

from lazyapply_core.domain import (
    Evidence,
    Job,
    JobMatch,
    MatchStatus,
    RequirementKind,
    Verdict,
)
from lazyapply_core.tui.job_look import status_markup
from lazyapply_core.tui.theme import PALETTE

SECTIONS: tuple[tuple[MatchStatus, str, str, str], ...] = (
    (MatchStatus.NONE, "GAPS", "✕", PALETTE["move-drop"]),
    (MatchStatus.PARTIAL, "PARTLY MET", "◑", PALETTE["warning"]),
    (MatchStatus.STRONG, "MET", "✓", PALETTE["fit"]),
)
"""Status, heading, mark and colour, in reading order."""


def title_line(job: Job) -> str:
    """The top bar: role, company, and the same status the dashboard shows."""
    title = escape(job.title or "this posting")
    company = f" at [{PALETTE['company']}]{escape(job.company)}[/]" if job.company else ""

    return f"[b {PALETTE['role']}]{title}[/]{company}   {status_markup(job, None)}"


def summary_line(job: Job) -> str:
    """What the verdict means, counted from the matches it was computed from."""
    meaning = (
        "real gaps, but arguable: worth a second look"
        if job.verdict == Verdict.BORDERLINE.value
        else "too many must-haves are unmet, so no CV was written"
    )
    musts = [m for m in job.matches if m.requirement.kind is RequirementKind.MUST_HAVE]
    if not musts:
        return f"[{PALETTE['muted']}]{meaning}[/]"
    counts = (
        f"{sum(m.match.status is status for m in musts)} {word}"
        for status, word in (
            (MatchStatus.STRONG, "met"),
            (MatchStatus.PARTIAL, "partly"),
            (MatchStatus.NONE, "unmet"),
        )
    )

    return f"[{PALETTE['muted']}]{meaning}   ·   must-haves: {', '.join(counts)}[/]"


def matches_view(job: Job, evidence: Mapping[str, Evidence]) -> RenderableType:
    """Every requirement under its status, with the reason and the citations."""
    if not job.matches:
        return _gap_ids(job)
    parts: list[RenderableType] = []
    for status, name, mark, colour in SECTIONS:
        found = sorted(
            (m for m in job.matches if m.match.status is status),
            key=lambda m: m.requirement.kind is not RequirementKind.MUST_HAVE,
        )
        if not found:
            continue
        parts += [_heading(name), Text()]
        for item in found:
            parts += [_entry(item, mark, colour, evidence), Text()]

    return Group(*parts)


def _entry(
    item: JobMatch, mark: str, colour: str, evidence: Mapping[str, Evidence]
) -> RenderableType:
    """The requirement, then its reason and citations hanging under the text."""
    grid = Table.grid(padding=(0, 1))
    grid.add_column(width=3, justify="right")
    grid.add_column(ratio=1)
    asked = Text.assemble(
        (item.requirement.text, "bold"), (f"   {item.requirement.kind.label}", PALETTE["muted"])
    )
    grid.add_row(Text(mark, style=colour), asked)
    grid.add_row("", Text(item.match.rationale))
    for evidence_id in item.match.evidence_ids:
        grid.add_row("", Text(f"→ {_source(evidence_id, evidence)}", style=PALETTE["link"]))

    return grid


def _source(evidence_id: str, evidence: Mapping[str, Evidence]) -> str:
    block = evidence.get(evidence_id)
    if block is None:
        return f"{evidence_id} (no longer in your evidence)"

    return f"{block.title} · {block.context}" if block.context else block.title


def _gap_ids(job: Job) -> RenderableType:
    """For a job run before matches were kept: its ``job.json`` has ids only."""
    lines = [Text.assemble(("  • ", PALETTE["bullet"]), gap) for gap in job.gaps]
    note = Text(
        "Only the names of the gaps were kept for this posting. Paste it again for the details.",
        style=PALETTE["muted"],
    )

    return Group(_heading("GAPS"), Text(), *lines, Text(), note)


def _heading(name: str) -> Text:
    return Text(f"▍{name}", style=f"bold {PALETTE['accent']}")
