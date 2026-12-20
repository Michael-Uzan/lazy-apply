"""The Textual application: one theme, one session, one queue, the dashboard first.

The app owns the queue so it outlives every screen: opening a CV to review
it does not stop the postings behind it. Jobs left ``running`` by a process
that died go back to ``queued`` before the queue first looks, here rather
than in the command, so every way of starting the app gets the same
guarantee (spec, "Jobs on disk").
"""

from __future__ import annotations

from textual.app import App

from lazyapply_core.home import HomeError
from lazyapply_core.llm.claude_code import stop_running
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.dashboard import DashboardScreen
from lazyapply_core.tui.queue import QueueChanged, QueueFinished, QueueRunner
from lazyapply_core.tui.review.screen import ReviewScreen
from lazyapply_core.tui.reviser import Revised, Reviser
from lazyapply_core.tui.session import Session, retuned
from lazyapply_core.tui.settings_screen import SettingsChanged
from lazyapply_core.tui.theme import AURORA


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
        self.register_theme(AURORA)
        self.theme = AURORA.name

    def on_mount(self) -> None:
        self.session.jobs.requeue_running(self.session.profile.profile_id)
        self.push_screen(DashboardScreen(self.session, self.queue, self.reviser))
        self.queue.kick()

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

    def on_settings_changed(self, message: SettingsChanged) -> None:
        """One new session for everything that starts from now on. A posting
        or a move already running keeps the one it started with."""
        try:
            session = retuned(self.session, message.settings)
        except HomeError as exc:
            self.notify(f"settings saved, not in use: {exc}", severity="error", markup=False)
            return
        self.session = session
        self.queue.use(session)
        self.reviser.use(session)
        for screen in self.screen_stack:
            if isinstance(screen, DashboardScreen):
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
