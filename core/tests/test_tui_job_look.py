"""How a job reads on the dashboard before and after its role is known."""

from __future__ import annotations

from rich.console import Console

from lazyapply_core.domain import Job, JobState, Mode
from lazyapply_core.tui.job_look import headline, job_row


def _job(state: JobState, title: str | None = None) -> Job:
    return Job(
        job_id="2026-12-17-0001-0001",
        profile_id="dana",
        mode=Mode.DEEP,
        state=state,
        created_at="2026-12-17T00:01:00",
        title=title,
    )


def _plain(job: Job, preview: str | None) -> str:
    console = Console(width=160, record=True)
    console.print(job_row(job, None, preview))

    return console.export_text()


def test_a_posting_is_named_by_its_first_line_until_its_role_is_read() -> None:
    """Catches a placeholder like "(in the queue)" on every waiting row:
    three of them and the owner cannot tell which posting is which."""
    preview = headline("\n  \n  Backend Engineer — Payments  \nAcme · Remote\n")

    shown = _plain(_job(JobState.QUEUED), preview)

    assert preview == "Backend Engineer — Payments"
    assert "Backend Engineer — Payments" in shown
    assert "in the queue" not in shown


def test_the_extracted_title_wins_over_the_first_line() -> None:
    """Catches the preview kept after extraction: the first line of a
    LinkedIn copy is not always the title, and the role's title is."""
    shown = _plain(_job(JobState.READY, title="Senior Full-Stack Engineer"), "About the job")

    assert "Senior Full-Stack Engineer" in shown
    assert "About the job" not in shown


def test_a_blank_posting_has_no_headline() -> None:
    """Catches an empty string shown as a name, which reads as a bug."""
    assert headline(" \n\t\n") is None
