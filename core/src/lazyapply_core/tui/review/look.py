"""How a row and the two top bars look: Rich renderables and markup, no state.

Out of ``screen.py`` so the screen holds behaviour and this holds the spec's
"Review" layout: no blank line between bullets, wrapped lines hanging under
the text, entry heads coloured by role (company, dates, title), headings with
no rule. Pure, so a test can read what a bar says without a terminal.
"""

from __future__ import annotations

from pathlib import Path

from rich.console import RenderableType
from rich.markup import escape
from rich.table import Table
from rich.text import Text

from lazyapply_core.compose.store import StoredCv
from lazyapply_core.domain import Job
from lazyapply_core.tui.review.rows import Row, RowKind
from lazyapply_core.tui.theme import PALETTE

SECTION_TITLES: dict[str, str] = {
    "summary": "SUMMARY",
    "experience": "EXPERIENCE",
    "education": "EDUCATION",
    "projects": "PROJECTS",
    "hobbies": "HOBBIES",
}
"""Sections that get a heading line. Contact sits under the name, unheaded."""


def heading(section: str) -> Text:
    return Text.from_markup(f"[b {PALETTE['accent']}]▍{SECTION_TITLES[section]}[/]")


def row_prompt(row: Row) -> RenderableType:
    """One row as the CV pane shows it."""
    if row.heading and row.section == "contact":
        return Text(row.text, style=f"bold {PALETTE['text']}")
    if row.heading or row.kind is RowKind.PROJECT:
        return Text.from_markup(_head_markup(row))
    if row.kind is RowKind.BULLET:
        grid = Table.grid(padding=(0, 1))
        grid.add_column(width=3, justify="right")
        grid.add_column(ratio=1)
        grid.add_row(Text("•", style=PALETTE["bullet"]), Text(row.text))
        return grid

    return Text(row.text, style=PALETTE["muted"] if row.section == "contact" else "")


def _head_markup(row: Row) -> str:
    parts = [f"[b {PALETTE['company']}]{escape(row.text)}[/]"]
    if row.period:
        parts.append(f"[{PALETTE['dates']}]{escape(row.period)}[/]")
    if row.detail:
        parts.append(f"[{PALETTE['role']}]{escape(row.detail)}[/]")

    return f"[{PALETTE['muted']}] · [/]".join(parts)


def version_text(stored: StoredCv) -> str:
    """``v1 original`` or ``v3 revised from v2``."""
    parent = stored.manifest.parent
    if parent is None:
        return f"v{stored.version} original"

    return f"v{stored.version} revised from v{parent}"


def role_line(job: Job, stored: StoredCv) -> str:
    """Bar one: role, company, the verdict, and the version."""
    role = stored.manifest.role
    company = f" at [{PALETTE['company']}]{escape(role.company)}[/]" if role.company else ""
    fit = f"[{PALETTE['fit']}]● you fit this role[/]"

    return f"[b {PALETTE['role']}]{escape(role.title)}[/]{company}   {fit}   {version_text(stored)}"


def export_line(job: Job, stored: StoredCv, held: int | None) -> str:
    """Bar two: whether ``out/`` holds the live version, and where. ``held`` is
    what the file holds now (``held_version``), not what this job last wrote."""
    if job.exported_path is None or not Path(job.exported_path).is_file():
        return f"[{PALETTE['muted']}]○ not exported yet[/]"
    where = escape(_short(job.exported_path))
    if held == stored.version:
        return f"[{PALETTE['fit']}]✓ exported[/]   {where}"

    stale = f"[{PALETTE['warning']}]● v{stored.version} not exported[/]"
    holds = f"v{held}" if held is not None else "another CV"

    return f"{stale}   {where} holds {holds}"


def stale_line(reason: str) -> str:
    """Bar three, only when the CV can be read and exported but not revised."""
    warning = f"[{PALETTE['warning']}]● can't be revised[/]"

    return f"{warning}   {escape(reason)}   [b]R[/] run this posting again"


def _short(path: str) -> str:
    """The path from ``out/`` on, when it has one: the rest is the same every time."""
    parts = Path(path).parts
    if "out" in parts:
        return str(Path(*parts[parts.index("out") :]))

    return path
