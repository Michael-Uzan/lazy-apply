"""The Textual application: one theme, one session, one queue, six tabs.

The app owns the queue so it outlives every screen: opening a CV to review
it does not stop the postings behind it. Jobs left ``running`` by a process
that died go back to ``queued`` before the queue first looks, here rather
than in the command, so every way of starting the app gets the same
guarantee (spec, "Jobs on disk").

Each tab is a Textual *mode*: a stack of screens of its own, kept whole while another is in front.
That is what keeps typing, cursors and an open CV over a switch: nothing is closed. Opening the
screens afresh on every switch was the simpler way and would have lost all three.

The price is that news must be carried to screens that do not show. ``screen_stack`` holds the
open tab's screens only, so everything here goes through ``screens``. The six are built at the
start, so there is always one to tell, and a tab that was never opened has no widgets yet: each
screen takes news before it is mounted and reads afresh when it is.

A plain ``kill`` closes the app the way ``q`` does, but never asks about
unsaved typing: nobody may be there to answer. Python's default ends the
process where it stands, which left the terminal without a working Enter or
Ctrl+C for the next program, and any ``claude`` call still running.
"""

from __future__ import annotations

import asyncio
import signal
from collections.abc import Iterator
from typing import Any, ClassVar

from textual.app import App
from textual.binding import Binding, BindingType
from textual.screen import ModalScreen, Screen
from textual.timer import Timer

from lazyapply_core.domain import Job, JobState
from lazyapply_core.llm.claude_code import stop_running
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.dashboard import DashboardScreen
from lazyapply_core.tui.failed import FailedScreen
from lazyapply_core.tui.fit_result import FitResultScreen
from lazyapply_core.tui.info.screen import InfoScreen
from lazyapply_core.tui.profile.evidence_screen import EvidenceScreen
from lazyapply_core.tui.profile.facts_screen import FactsScreen
from lazyapply_core.tui.profile.polish_call import Polished
from lazyapply_core.tui.profile.polish_screen import PolishScreen
from lazyapply_core.tui.profile.tab_screen import ProfileSaved, ProfileTab
from lazyapply_core.tui.queue import QueueChanged, QueueFinished, QueueRunner
from lazyapply_core.tui.reload import (
    FAILED,
    STORIES_LATE,
    FilesChecked,
    Reloaded,
    ReloadFailed,
    ReloadRunner,
)
from lazyapply_core.tui.review.screen import ReviewScreen
from lazyapply_core.tui.reviser import Revised, Reviser
from lazyapply_core.tui.session import Session, retuned
from lazyapply_core.tui.settings_screen import SettingsChanged, SettingsScreen
from lazyapply_core.tui.tabs.bar import TabBar, TypingChanged
from lazyapply_core.tui.tabs.bar_look import Cell, cells
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.tabs.steps import opening_tab, ready
from lazyapply_core.tui.tabs.unready import READY
from lazyapply_core.tui.tabs.unsaved import quit_question, unsaved
from lazyapply_core.tui.theme import AURORA

MODEL_SETTLES_S = 2.0
"""How long the choice of a model must stand before a posting starts on it. ``enter`` steps
through the models, so the next one may be a key press away."""

KILLED = 128 + signal.SIGTERM
"""The exit code after a ``kill``, as a shell reports it."""


class LazyApplyApp(App[None]):
    TITLE = "lazy apply"
    ENABLE_COMMAND_PALETTE = False
    """Its theme picker offers themes without the ``$c-`` colours the screens
    use, and choosing one closed the app. One theme, as the spec says."""

    BINDINGS: ClassVar[list[BindingType]] = [
        *(Binding(str(tab.number), f"tab('{tab}')", show=False) for tab in Tab),
        Binding("q", "quit", show=False),
    ]
    """On the app, so they work on every full screen, are text in a field, and stop at a box
    that is open over one."""

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.session = session
        self.background = Background(self)
        self.queue = QueueRunner(self.background, session)
        self.reviser = Reviser(self.background, session)
        self.reloads = ReloadRunner(self.background, session)
        self.register_theme(AURORA)
        self.theme = AURORA.name
        self._evidence = EvidenceScreen(session)
        self._facts = FactsScreen(session, self._evidence.open_story)
        self._dashboard = DashboardScreen(session, self.queue)
        self._review = ReviewScreen(session, self.reviser)
        self.tabs: dict[Tab, Screen[Any]] = {
            Tab.INFO: InfoScreen(session),
            Tab.SETTINGS: SettingsScreen(session),
            Tab.FACTS: self._facts,
            Tab.EVIDENCE: self._evidence,
            Tab.DASHBOARD: self._dashboard,
            Tab.REVIEW: self._review,
        }
        self._jobs: tuple[Job, ...] = ()
        """The postings as last read, so a keystroke does not read the job folders."""
        self._dots: frozenset[Tab] = frozenset()
        self._was_ready = ready(session)
        """Whether every step was finished at the last look, so the end of the last is said once."""
        self._settle_timer: Timer | None = None
        """Runs while a model was just changed; ends the queue's wait."""
        self._asking = False
        """True while the quit question is up."""

    def on_mount(self) -> None:
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, self._killed)
        self.session.jobs.requeue_running(self.session.profile.profile_id)
        for tab, screen in self.tabs.items():
            self.add_mode(tab, lambda screen=screen: screen)  # type: ignore[misc]  # mypy cannot infer a default's type here
        self.refresh_bars()
        self.switch_mode(opening_tab(self.session))
        self.queue.kick()

    def _killed(self) -> None:
        self.exit(return_code=KILLED)

    def on_unmount(self) -> None:
        """Every way out ends here. Work in progress is dropped, not waited
        for: its job is still ``running`` on disk and is requeued next time."""
        self.background.stop()
        stop_running()

    # -- the tabs --------------------------------------------------------------

    def screens(self) -> Iterator[Screen[Any]]:
        """Every tab's screen, opened or not, then what is open inside each."""
        yield from self.tabs.values()
        for tab, screen in self.tabs.items():
            try:
                stack = self.get_screen_stack(tab)
            except KeyError:  # never opened
                continue
            yield from (inside for inside in stack if inside is not screen)

    def action_tab(self, name: str) -> None:
        """Go to a tab. Nothing under a box, whose question would be left behind."""
        if not isinstance(self.screen, ModalScreen):
            self.switch_mode(Tab(name))

    def open_review(self, job: Job) -> None:
        """Show ``job``'s CV on Review and go there."""
        self._review.open_job(job)
        self.refresh_bars()
        self.action_tab(Tab.REVIEW)

    def refresh_bars(self) -> None:
        """Read the postings once and give every bar its cells."""
        self._jobs = self.session.jobs.jobs(self.session.profile.profile_id)
        self._draw_bars()

    def _draw_bars(self) -> None:
        drawn = self._cells()
        for screen in self.screens():
            for bar in screen.query(TabBar):
                bar.show(drawn)

    def _cells(self) -> tuple[Cell, ...]:
        paused = self.queue.paused_reason is not None

        return cells(
            self.session, self._jobs, paused=paused, review=self._review.job, unsaved=self._dots
        )

    def on_tab_bar_ready(self, message: TabBar.Ready) -> None:
        message.bar.show(self._cells())

    def on_typing_changed(self, message: TypingChanged) -> None:
        """One key in a form. The bars are drawn again only when a dot comes or goes."""
        dots = frozenset(self._unsaved())
        if dots != self._dots:
            self._dots = dots
            self._draw_bars()

    # -- leaving ---------------------------------------------------------------

    def _unsaved(self) -> dict[Tab, str]:
        polish = next((each for each in self.screens() if isinstance(each, PolishScreen)), None)

        return unsaved(self._facts, self._evidence, polish)

    async def action_quit(self) -> None:
        """``q``, and ``ctrl+q``, which also works in a field and over a box."""
        if self._asking:
            return
        places = self._unsaved()
        if not places:
            self.exit()
            return

        def answered(leave: bool | None) -> None:
            self._asking = False
            if leave:
                self.exit()

        self._asking = True
        self.push_screen(Confirm(quit_question(places)), answered)

    # -- news ------------------------------------------------------------------

    def on_revised(self, message: Revised) -> None:
        self.reviser.finished(message.plan_key)
        self.notify(message.text, severity=message.severity, markup=False)  # type: ignore[arg-type]  # one of Textual's literals
        self._review.revised(message.plan_key)

    async def on_polished(self, message: Polished) -> None:
        """Each polish screen knows whether the call was its own."""
        for screen in list(self.screens()):
            if isinstance(screen, PolishScreen):
                await screen.polished(message)

    def on_settings_changed(self, message: SettingsChanged) -> None:
        """One new session for everything that starts from now on. A posting
        or a move already running keeps the one it started with. ``claude`` may
        have been found, so a waiting posting may start, unless a model changed: then the
        queue waits until the choice has stood for a moment."""
        self._hand_over(retuned(self.session, message.settings))
        if self.queue.settling:
            if self._settle_timer is not None:
                self._settle_timer.stop()
            self._settle_timer = self.set_timer(MODEL_SETTLES_S, self.queue.settled)
        self.queue.kick()

    def on_profile_saved(self, message: ProfileSaved) -> None:
        self.reloads.request(self.session)

    def on_files_checked(self, message: FilesChecked) -> None:
        self.reloads.request(self.session)

    def on_reloaded(self, message: Reloaded) -> None:
        """Settings changed during the reload are kept; a waiting posting may start now. Files
        that could be read and not put to use are a failure to the owner all the same."""
        if message.session.waiting:
            said = STORIES_LATE if message.session.evidence else FAILED
            self._not_in_use(f"{said}{message.session.waiting}")
        self._hand_over(retuned(message.session, self.session.settings))
        self.reloads.finished(self.session)
        self.queue.kick()

    def on_reload_failed(self, message: ReloadFailed) -> None:
        self.reloads.failed(self.session)
        self._not_in_use(message.text)

    def _not_in_use(self, text: str) -> None:
        self.notify(text, severity="warning", markup=False)

    def _hand_over(self, session: Session) -> None:
        self.session = session
        self.queue.use(session)
        self.reviser.use(session)
        for screen in self.screens():
            if isinstance(
                screen,
                InfoScreen
                | DashboardScreen
                | ProfileTab
                | ReviewScreen
                | SettingsScreen
                | FitResultScreen
                | FailedScreen
                | PolishScreen,
            ):
                screen.use(session)
        self.refresh_bars()
        self._say_when_ready()

    def _say_when_ready(self) -> None:
        """The user stays where they are: a jump to the dashboard would take a half-written
        story off the screen."""
        now = ready(self.session)
        if now and not self._was_ready:
            self.notify(READY, markup=False)
        self._was_ready = now

    def on_queue_changed(self, message: QueueChanged) -> None:
        self._jobs_changed()

    def on_queue_finished(self, message: QueueFinished) -> None:
        self.queue.finished()
        self._jobs_changed()

    def _jobs_changed(self) -> None:
        """A posting came, went or moved. Review lets go of one that has no CV any more:
        removed, or back in the queue."""
        self._dashboard.refresh_jobs()
        shown = self._review.job
        if shown is not None:
            job = self.session.jobs.get(shown.job_id)
            if job is None or job.state not in (JobState.READY, JobState.EXPORTED):
                self._review.clear()
        self.refresh_bars()
