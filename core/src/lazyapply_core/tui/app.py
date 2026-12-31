"""The Textual application: one theme, one session, one queue, the dashboard first.

The app owns the queue so it outlives every screen: opening a CV to review
it does not stop the postings behind it. Jobs left ``running`` by a process
that died go back to ``queued`` before the queue first looks, here rather
than in the command, so every way of starting the app gets the same
guarantee (spec, "Jobs on disk").

A plain ``kill`` closes the app the way ``q`` does. Python's default ends the
process where it stands, which left the terminal without a working Enter or
Ctrl+C for the next program, and any ``claude`` call still running.
"""

from __future__ import annotations

import asyncio
import signal

from textual.app import App

from lazyapply_core.llm.claude_code import stop_running
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.dashboard import DashboardScreen
from lazyapply_core.tui.profile.polish_call import Polished
from lazyapply_core.tui.profile.polish_screen import PolishScreen
from lazyapply_core.tui.profile.screen import ProfileSaved, ProfileScreen
from lazyapply_core.tui.queue import QueueChanged, QueueFinished, QueueRunner
from lazyapply_core.tui.reload import FilesChecked, Reloaded, ReloadFailed, ReloadRunner
from lazyapply_core.tui.review.screen import ReviewScreen
from lazyapply_core.tui.reviser import Revised, Reviser
from lazyapply_core.tui.session import Session, retuned
from lazyapply_core.tui.settings_screen import SettingsChanged
from lazyapply_core.tui.theme import AURORA

KILLED = 128 + signal.SIGTERM
"""The exit code after a ``kill``, as a shell reports it."""


class LazyApplyApp(App[None]):
    TITLE = "lazy apply"
    ENABLE_COMMAND_PALETTE = False
    """Its theme picker offers themes without the ``$c-`` colours the screens
    use, and choosing one closed the app. One theme, as the spec says."""

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.session = session
        self.background = Background(self)
        self.queue = QueueRunner(self.background, session)
        self.reviser = Reviser(self.background, session)
        self.reloads = ReloadRunner(self.background, session)
        self.register_theme(AURORA)
        self.theme = AURORA.name

    def on_mount(self) -> None:
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, self._killed)
        self.session.jobs.requeue_running(self.session.profile.profile_id)
        self.push_screen(DashboardScreen(self.session, self.queue, self.reviser))
        if not self.session.evidence:
            self.push_screen(ProfileScreen(self.session, "facts"))
        self.queue.kick()

    def _killed(self) -> None:
        self.exit(return_code=KILLED)

    def on_unmount(self) -> None:
        """Every way out ends here. Work in progress is dropped, not waited
        for: its job is still ``running`` on disk and is requeued next time."""
        self.background.stop()
        stop_running()

    def on_revised(self, message: Revised) -> None:
        self.reviser.finished(message.plan_key)
        self.notify(message.text, severity=message.severity, markup=False)  # type: ignore[arg-type]  # one of Textual's literals
        for screen in self.screen_stack:
            if isinstance(screen, ReviewScreen):
                screen.revised(message.plan_key)

    async def on_polished(self, message: Polished) -> None:
        """Each polish screen knows whether the call was its own."""
        for screen in self.screen_stack:
            if isinstance(screen, PolishScreen):
                await screen.polished(message)

    def on_settings_changed(self, message: SettingsChanged) -> None:
        """One new session for everything that starts from now on. A posting
        or a move already running keeps the one it started with."""
        self._hand_over(retuned(self.session, message.settings))

    def on_profile_saved(self, message: ProfileSaved) -> None:
        self.reloads.request(self.session)

    def on_files_checked(self, message: FilesChecked) -> None:
        self.reloads.request(self.session)

    def on_reloaded(self, message: Reloaded) -> None:
        """Settings changed during the reload are kept; a waiting posting may start now."""
        self._hand_over(retuned(message.session, self.session.settings))
        self.reloads.finished(self.session)
        self.queue.kick()

    def on_reload_failed(self, message: ReloadFailed) -> None:
        self.reloads.failed(self.session)
        self.notify(message.text, severity="warning", markup=False)

    def _hand_over(self, session: Session) -> None:
        self.session = session
        self.queue.use(session)
        self.reviser.use(session)
        for screen in self.screen_stack:
            if isinstance(screen, DashboardScreen | ProfileScreen):
                screen.use(session)

    def on_queue_changed(self, message: QueueChanged) -> None:
        self._refresh_dashboards()

    def on_queue_finished(self, message: QueueFinished) -> None:
        self.queue.finished()
        self._refresh_dashboards()

    def _refresh_dashboards(self) -> None:
        for screen in self.screen_stack:
            if isinstance(screen, DashboardScreen):
                screen.refresh_jobs()
