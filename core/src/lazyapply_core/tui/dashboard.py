"""The first screen: every pasted posting, what became of it, and the queue.

A list over the job folders, newest first, redrawn whenever the queue says a
job moved. The screen decides nothing about a job: what ``enter`` opens
follows from its state, retry and removal go through the state table and the
store, and a refusal from either is shown as its own sentence.

``enter`` on a queued or running job opens nothing -- there is nothing to
show yet, and saying so beats an empty screen.

``t``, ``e`` and ``D`` change a job the worker may be saving at the same
moment, so they go through the queue (``set_mode``, ``edit``, ``remove``),
which holds the one lock on ``job.json``. ``e`` edits only a waiting posting; on one that has run it
shows the text read-only, because its CV was made from exactly that text.
"""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from rich.markup import escape
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal
from textual.screen import Screen
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from lazyapply_core.domain import Job, JobState, Mode
from lazyapply_core.jobs.states import IllegalTransition
from lazyapply_core.tui import job_look
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.failed import FailedScreen
from lazyapply_core.tui.fit_result import FitResultScreen
from lazyapply_core.tui.paste import Pasted, PasteScreen
from lazyapply_core.tui.posting_view import PostingView
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.facts_screen import FactsScreen
from lazyapply_core.tui.queue import QueueRunner
from lazyapply_core.tui.review.screen import ReviewScreen
from lazyapply_core.tui.reviser import Reviser
from lazyapply_core.tui.session import NO_EVIDENCE, Session, open_posting
from lazyapply_core.tui.settings_screen import SettingsScreen
from lazyapply_core.tui.theme import PALETTE, styled

KEY_HELP = (
    "n paste a posting   e edit / view   t deep / quick   enter open   l open posting\n"
    "r retry   D remove   p pause / resume   f hard facts   v evidence   s settings   q quit"
)


class DashboardScreen(Screen[None]):
    DEFAULT_CSS = """
    DashboardScreen { background: $c-background; padding: 1 2; }
    #header { height: auto; background: $c-bars; padding: 1 2; }
    #who { width: 1fr; }
    #queue { width: auto; }
    #banner { height: auto; background: $c-bars; padding: 0 2 1 2; display: none; }
    #banner.paused { display: block; }
    #jobs {
        height: 1fr; margin-top: 1; padding: 1 2;
        border: round $c-bars; background: $c-background; border-title-color: $c-muted;
    }
    #jobs > .option-list--option-highlighted { background: $c-selection; }
    #empty { color: $c-muted; padding: 1 2; height: auto; }
    #keys { height: auto; background: $c-bars; color: $c-muted; padding: 1 2; margin-top: 1; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("j", "cursor(1)", show=False),
        Binding("k", "cursor(-1)", show=False),
        Binding("n", "paste", show=False),
        Binding("l", "posting", show=False),
        Binding("e", "edit", show=False),
        Binding("t", "mode", show=False),
        Binding("r", "retry", show=False),
        Binding("D", "remove", show=False),
        Binding("p", "pause", show=False),
        Binding("f", "profile('facts')", show=False),
        Binding("v", "profile('evidence')", show=False),
        Binding("s", "settings", show=False),
        Binding("q", "quit", show=False),
    ]

    def __init__(self, session: Session, queue: QueueRunner, reviser: Reviser) -> None:
        super().__init__()
        self._session = session
        self._queue = queue
        self._reviser = reviser
        self._jobs: tuple[Job, ...] = ()

    def compose(self) -> ComposeResult:
        with Horizontal(id="header"):
            profile = self._session.profile
            # The name alone is the same on every profile one person has.
            owner = f"{escape(profile.name)} · {profile.profile_id}"
            who = f"[b {PALETTE['accent']}]lazy apply[/] · {owner}"
            yield Static(styled(who), id="who")
            yield Static(id="queue")
        yield Static(id="banner")
        jobs = OptionList(id="jobs")
        jobs.border_title = "postings, newest first"
        yield jobs
        yield Static(KEY_HELP, id="keys")

    def on_mount(self) -> None:
        self.refresh_jobs()

    def use(self, session: Session) -> None:
        """Settings changed: screens opened from here get ``session``."""
        self._session = session

    def on_screen_resume(self) -> None:
        self.refresh_jobs()

    # -- reading -----------------------------------------------------------

    def status_of(self, job_id: str) -> str:
        """A job's status column as plain text. What the tests read."""
        job = next(job for job in self._jobs if job.job_id == job_id)

        return Text.from_markup(job_look.status_markup(job, self._queue.stage_of(job_id))).plain

    def banner_text(self) -> str:
        reason = self._queue.paused_reason

        return Text.from_markup(job_look.banner_markup(reason)).plain if reason else ""

    def mode_of(self, job_id: str) -> str:
        """A job's mode as the list shows it. What the tests read."""
        job = next(job for job in self._jobs if job.job_id == job_id)

        return job.mode.value

    def select(self, job_id: str) -> None:
        self.query_one("#jobs", OptionList).highlighted = self._index_of(job_id)

    def refresh_jobs(self) -> None:
        """Reread the job folders and redraw, keeping the cursor on its job."""
        self._jobs = self._session.jobs.jobs(self._session.profile.profile_id)
        paused = self._queue.paused_reason
        self.query_one("#queue", Static).update(
            styled(job_look.queue_line(self._jobs, paused=bool(paused)))
        )
        banner = self.query_one("#banner", Static)
        banner.set_class(paused is not None, "paused")
        banner.update(styled(job_look.banner_markup(paused)) if paused else "")
        listing = self.query_one("#jobs", OptionList)
        kept = self._selected()
        listing.clear_options()
        if not self._jobs:
            listing.add_option(Option("no postings yet — press n to paste one", disabled=True))
            return
        for job in self._jobs:
            listing.add_option(
                Option(
                    job_look.job_row(job, self._queue.stage_of(job.job_id), self._preview(job)),
                    id=job.job_id,
                )
            )
        ids = [job.job_id for job in self._jobs]
        listing.highlighted = self._index_of(kept.job_id) if kept and kept.job_id in ids else 0

    def _preview(self, job: Job) -> str | None:
        """The first line of an untitled job's posting; read from disk, so an
        edit shows at once. A file that cannot be read just has no preview."""
        if job.title:
            return None
        try:
            return job_look.headline(self._session.jobs.posting(job.job_id))
        except OSError:
            return None

    def _selected(self) -> Job | None:
        option = self.query_one("#jobs", OptionList).highlighted_option
        if option is None or option.id is None:
            return None

        return next((job for job in self._jobs if job.job_id == option.id), None)

    def _index_of(self, job_id: str) -> int:
        return self.query_one("#jobs", OptionList).get_option_index(job_id)

    # -- keys --------------------------------------------------------------

    def action_cursor(self, step: int) -> None:
        listing = self.query_one("#jobs", OptionList)
        listing.action_cursor_down() if step > 0 else listing.action_cursor_up()

    def action_profile(self, tab: Literal["facts", "evidence"]) -> None:
        screen = FactsScreen if tab == "facts" else EvidenceScreen
        self.app.push_screen(screen(self._session))

    def action_paste(self) -> None:
        if not self._session.evidence:
            self.notify(NO_EVIDENCE)
            return

        def pasted(result: Pasted | None) -> None:
            if result is None:
                return
            self._session.jobs.add(
                result.posting,
                profile_id=self._session.profile.profile_id,
                mode=result.mode,
                now=datetime.now(),
                url=result.url,
            )
            self.refresh_jobs()
            self._queue.kick()

        self.app.push_screen(PasteScreen(default_mode=self._session.settings.default_mode), pasted)

    def action_mode(self) -> None:
        job = self._selected()
        if job is None:
            return
        other = Mode.QUICK if job.mode is Mode.DEEP else Mode.DEEP
        if self._queue.set_mode(job.job_id, other) is None:
            self.notify("it has finished, so the mode no longer decides anything")
            return
        self.refresh_jobs()

    def action_edit(self) -> None:
        job = self._selected()
        if job is None:
            return
        try:
            posting = self._session.jobs.posting(job.job_id)
        except OSError as exc:
            self.notify(f"this posting cannot be read: {exc}", severity="warning", markup=False)
            return
        if job.state is not JobState.QUEUED:
            self.app.push_screen(PostingView(job, posting, self._session.opener))
            return
        current = Pasted(posting=posting, mode=job.mode, url=job.url)

        def edited(result: Pasted | None) -> None:
            if result is None:
                return
            if not self._queue.edit(job.job_id, result.posting, result.url):
                self.notify(
                    "it started while you were editing, so nothing was saved", severity="warning"
                )
                return
            if result.mode is not job.mode:
                self._queue.set_mode(job.job_id, result.mode)
            self.refresh_jobs()

        self.app.push_screen(PasteScreen(current), edited)

    def action_posting(self) -> None:
        job = self._selected()
        if job is not None:
            open_posting(self, job, self._session.opener)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        job = self._selected()
        if job is None:
            return
        if job.state in (JobState.READY, JobState.EXPORTED):
            review = ReviewScreen(self._session, self._reviser)
            review.open_job(job)
            self.app.push_screen(review)
        elif job.state is JobState.DOESNT_FIT:
            self.app.push_screen(FitResultScreen(self._session, job, self._queue))
        elif job.state is JobState.FAILED:
            self.app.push_screen(FailedScreen(self._session, job, self._queue))
        else:
            self.notify("nothing to open yet — it is still in the queue")

    def action_retry(self) -> None:
        job = self._selected()
        if job is None or not self._queue.retry(job.job_id):
            no_evidence = job is not None and not self._session.evidence
            self.notify(
                NO_EVIDENCE
                if no_evidence
                else "only a posting that failed or did not fit can be retried"
            )
            return
        self.refresh_jobs()

    def action_remove(self) -> None:
        job = self._selected()
        if job is None:
            return

        def answered(yes: bool | None) -> None:
            if not yes:
                return
            try:
                self._queue.remove(job.job_id)
            except IllegalTransition as exc:
                self.notify(str(exc), severity="warning", markup=False)
                return
            self.refresh_jobs()

        name = job.title or "this posting"
        question = f"Remove {name}? The pasted posting goes; out/ and .cache/ stay."
        self.app.push_screen(Confirm(question), answered)

    def action_pause(self) -> None:
        if self._queue.paused_reason is None:
            self._queue.pause()
        else:
            self._queue.resume()

    def action_settings(self) -> None:
        self.app.push_screen(SettingsScreen(self._session.settings))

    def action_quit(self) -> None:
        self.app.exit()
