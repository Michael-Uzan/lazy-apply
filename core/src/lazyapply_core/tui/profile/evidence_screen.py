"""The Evidence tab: the stories, one form at a time.

``evidence_pane`` owns the list, the form, the files and the writes. The screen gives it keys, and
what a polish needs from the app: the clients of the session in force and a thread to run on.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, cast

from textual.binding import Binding, BindingType

from lazyapply_core.service import Deps
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.profile.evidence_pane import EvidencePane
from lazyapply_core.tui.profile.open_story import OpenStory
from lazyapply_core.tui.profile.tab_screen import DELETED, SAVED, ProfileTab
from lazyapply_core.tui.reload import FilesChecked
from lazyapply_core.tui.tabs.names import Tab

if TYPE_CHECKING:
    from lazyapply_core.tui.app import LazyApplyApp


class EvidenceScreen(ProfileTab):
    TAB = Tab.EVIDENCE
    KEYS: ClassVar[str] = (
        "0-5 tabs   \N{LEFTWARDS ARROW} u my words  p polish \N{RIGHTWARDS ARROW}   "
        "a add   D delete   ctrl+s save   o open file   ctrl+r reload   esc leave a field   q quit"
    )
    """``u`` and ``p`` are a pair, back and forward, as undo and redo are; the arrows are signs,
    not keys."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("a", "add", show=False),
        Binding("D", "delete", show=False),
        Binding("p", "polish", show=False),
        Binding("u", "own_words", show=False),
    ]

    def make_pane(self) -> EvidencePane:
        settings = self._session.settings

        return EvidencePane(
            settings.evidence_dir,
            settings.profile_path,
            lambda: self._session,
            self._models,
            id="evidence",
        )

    @property
    def pane(self) -> EvidencePane:
        return self.query_one(EvidencePane)

    def _models(self) -> tuple[Deps, Background]:
        app = cast("LazyApplyApp", self.app)

        return self._session.deps, app.background

    async def on_screen_resume(self) -> None:
        """The list takes the keys unless something else has them: a box being typed in keeps
        its cursor over a visit elsewhere. Textual runs ``ProfileTab``'s handler as well."""
        if self.is_mounted and self.focused is None:
            self.pane.focus_list()

    def action_leave_field(self) -> None:
        """Back to the list, which keeps the arrows working; its keys are not text."""
        self.pane.focus_list()

    def story_name(self) -> str:
        """The story in the form, as a question names it."""
        return self.pane.story_name()

    def open_story(self) -> OpenStory | None:
        """The story being worked on: typed in, or with a polish open."""
        return self.pane.open_story() if self.is_mounted else None

    # -- keys ------------------------------------------------------------------

    def action_open(self) -> None:
        opener = self._session.opener
        target = self.pane.open_target()
        if target is not None:
            opener.open(target)
        else:
            opener.reveal(self._session.settings.evidence_dir)

    async def action_reload(self) -> None:
        """``ctrl+r``: the form from its file, and stories that wait are tried again now."""
        await super().action_reload()
        if self._session.waiting:
            self.post_message(FilesChecked())

    async def action_add(self) -> None:
        await self.pane.add()

    async def action_delete(self) -> None:
        await self.pane.delete()

    async def action_polish(self) -> None:
        await self.pane.polish()

    async def action_own_words(self) -> None:
        await self.pane.use_own_words()

    def on_evidence_pane_written(self, event: EvidencePane.Written) -> None:
        """A story was saved or deleted."""
        event.stop()
        self.announce(SAVED if event.kind == "saved" else DELETED)
