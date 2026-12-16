"""The Textual application: one theme, one session, one queue, the dashboard first.

The app owns the queue so it outlives every screen: opening a CV to review
it does not stop the postings behind it. Jobs left ``running`` by a process
that died go back to ``queued`` before the queue first looks, here rather
than in the command, so every way of starting the app gets the same
guarantee (spec, "Jobs on disk").
"""

from __future__ import annotations

from textual.app import App

from lazyapply_core.tui.dashboard import DashboardScreen
from lazyapply_core.tui.queue import QueueChanged, QueueFinished, QueueRunner
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.theme import AURORA


class LazyApplyApp(App[None]):
    TITLE = "lazy apply"

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.session = session
        self.queue = QueueRunner(self, session)
        self.register_theme(AURORA)
        self.theme = AURORA.name

    def on_mount(self) -> None:
        self.session.jobs.requeue_running(self.session.profile.profile_id)
        self.push_screen(DashboardScreen(self.session, self.queue))
        self.queue.kick()

    def on_queue_changed(self, message: QueueChanged) -> None:
        self._refresh_dashboards()

    def on_queue_finished(self, message: QueueFinished) -> None:
        self.queue.finished()
        self._refresh_dashboards()

    def _refresh_dashboards(self) -> None:
        for screen in self.screen_stack:
            if isinstance(screen, DashboardScreen):
                screen.refresh_jobs()
