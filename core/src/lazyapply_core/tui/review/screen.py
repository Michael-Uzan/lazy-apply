"""One CV, steered line by line: the review screen.

One screen for the whole run, not one per CV: ``open_job`` changes the CV it shows and ``clear``
leaves it with none, which is also how it starts. So every key must stand having no job.

Behaviour only; how things look is ``look.py`` and the side panel is
``detail.py``. Every decision is the service's: the screen asks
``available_moves`` what each row offers, sends the chosen move to
``revise_cv``, and shows a refusal as the service's own sentence. A key that
the service did not offer on a row says so instead of appearing to work.

A move is a model call (up to a minute on Claude Code), so the app's
``Reviser`` runs it and the other keys that change this CV wait, even when
another CV was opened meanwhile. Undo, redo and export
touch only the disk and run at once.

If the stored CV is gone from ``.cache/``, the screen shows the refusal and
``R`` puts the job back in the queue (spec, "Jobs on disk"). ``r`` stays
"regenerate", and with no CV on screen no move key does anything.

A CV that is there but cites evidence since renamed or removed is another
case: it cannot be revised, but it is finished, so it is shown, opened and
exported as usual, with the reason in the bar and the same ``R``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, cast

from rich.markup import escape
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from lazyapply_core.applications import held_version
from lazyapply_core.compose.store import StoredCv
from lazyapply_core.domain import TERM_MOVES, Job, JobState, Move, Revision
from lazyapply_core.home import HomeError
from lazyapply_core.jobs.run import export_job
from lazyapply_core.jobs.states import advance
from lazyapply_core.service import (
    USER_ERRORS,
    Moves,
    TargetMoves,
    available_moves,
    redo_cv,
    undo_cv,
)
from lazyapply_core.service.stored import current_cv
from lazyapply_core.tui.queue import QueueChanged
from lazyapply_core.tui.review import look
from lazyapply_core.tui.review.detail import MOVE_KEYS, detail_markup, move_label
from lazyapply_core.tui.review.links import open_link
from lazyapply_core.tui.review.rows import Row, build_rows
from lazyapply_core.tui.review.terms import TermPicker
from lazyapply_core.tui.reviser import Reviser
from lazyapply_core.tui.session import Session, open_posting
from lazyapply_core.tui.tabs.bar import TabBar
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.tabs.steps import hold_reason
from lazyapply_core.tui.theme import PALETTE, styled

if TYPE_CHECKING:
    from lazyapply_core.tui.app import LazyApplyApp

KEY_HELP = (
    "0-5 tabs  s shorter  e emphasize  d other example  r regenerate  x drop  u undo  U redo\n"
    "p export  o open PDF  f open folder  l open posting  enter open link  esc dashboard  q quit"
)

NO_CV = (
    "No CV open yet. When a posting on the Dashboard is ready, press enter on it\n"
    "and the CV opens here."
)
"""Shown in place of a CV."""

NO_MOVES = Moves(targets=(), suggestions=())


class ReviewScreen(Screen[None]):
    DEFAULT_CSS = """
    ReviewScreen { background: $c-background; padding: 1 2; }
    #bar { height: auto; background: $c-bars; padding: 1 2; margin-bottom: 1; }
    #body { height: 1fr; }
    #no-cv { height: 1fr; color: $c-muted; padding: 1 2; }
    #cv {
        width: 3fr; height: 1fr; margin-right: 2; padding: 1 2;
        border: round $c-bars; background: $c-background;
    }
    #cv > .option-list--option-highlighted { background: $c-selection; }
    #side { width: 2fr; padding: 1 2; border: round $c-bars; background: $c-side-panel; }
    #side { border-title-color: $c-muted; }
    #keys { height: auto; background: $c-bars; color: $c-muted; padding: 1 2; margin-top: 1; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("j", "cursor(1)", show=False),
        Binding("k", "cursor(-1)", show=False),
        *(Binding(key, f"move('{move.value}')", show=False) for move, key in MOVE_KEYS.items()),
        Binding("u", "undo", show=False),
        Binding("U", "redo", show=False),
        Binding("p", "export", show=False),
        Binding("o", "open_pdf", show=False),
        Binding("f", "folder", show=False),
        Binding("l", "posting", show=False),
        Binding("R", "retry", show=False),
        Binding("escape", "app.tab('dashboard')", show=False),
    ]

    def __init__(self, session: Session, reviser: Reviser) -> None:
        super().__init__()
        self._session = session
        self._job: Job | None = None
        self._reviser = reviser
        self._stored: StoredCv | None = None
        self._moves = NO_MOVES
        self.rows: tuple[Row, ...] = ()
        self.refusal: str | None = None
        """Why this CV cannot be revised; with ``_stored`` None, why there is none."""
        self._held: int | None = None
        """The version the file in ``out/`` holds, read at each reload."""

    def compose(self) -> ComposeResult:
        yield TabBar(Tab.REVIEW)
        yield Static(NO_CV, id="no-cv", markup=False)
        yield Static(id="bar")
        with Horizontal(id="body"):
            yield OptionList(id="cv")
            with VerticalScroll(id="side") as side:
                side.border_title = "selected line"
                yield Static(id="detail")
        yield Static(KEY_HELP, id="keys")

    def on_mount(self) -> None:
        self._reload()

    # -- which CV ----------------------------------------------------------

    @property
    def job(self) -> Job | None:
        """The posting whose CV is open."""
        return self._job

    def open_job(self, job: Job) -> None:
        """Show ``job``'s CV, from the top unless it is the one already open."""
        same = self._job is not None and self._job.job_id == job.job_id
        self._job = job
        if self.is_mounted:
            self._reload(self._cursor() if same else None)

    def clear(self) -> None:
        """Show no CV: the posting is gone, or back in the queue."""
        self._job = None
        if self.is_mounted:
            self._reload()

    def use(self, session: Session) -> None:
        """Files reloaded or settings changed: reread the open CV, keep the cursor."""
        self._session = session
        if self.is_mounted:
            self._reload(self._cursor())

    # -- reading -----------------------------------------------------------

    def bar_text(self) -> str:
        """Both top lines, as markup. What the tests read."""
        return str(self.query_one("#bar", Static).content)

    def target_for(self, row: Row) -> TargetMoves | None:
        found = (t for t in self._moves.targets if row.spec and t.target.spec() == row.spec)

        return next(found, None)

    def select(self, spec: str) -> None:
        self.select_row(next(i for i, row in enumerate(self.rows) if row.spec == spec))

    def select_row(self, index: int) -> None:
        self.query_one("#cv", OptionList).highlighted = self._option_index(index)

    def _reload(self, keep: int | None = None) -> None:
        self.query_one("#no-cv").display = self._job is None
        self.query_one("#bar").display = self._job is not None
        self.query_one("#body").display = self._job is not None
        if self._job is None:
            self._forget()
            return
        if self.focused is None:  # the list was hidden when the screen looked for one to focus
            self.query_one("#cv", OptionList).focus()
        self._job = self._session.jobs.get(self._job.job_id) or self._job
        try:
            if self._job.plan_key is None:
                raise ValueError("this job has no CV yet")
            self._stored = current_cv(
                self._job.plan_key,
                deps=self._session.deps,
                profile_id=self._session.profile.profile_id,
            )
        except USER_ERRORS as exc:
            self._show_refusal(str(exc))
            return
        self.refusal = None
        try:
            self._moves = available_moves(
                self._job.plan_key,
                profile=self._session.profile,
                evidence=self._session.evidence,
                deps=self._session.deps,
            )
        except USER_ERRORS as exc:
            self._moves = NO_MOVES
            self.refusal = str(exc)
        self._held = self._read_held(self._job, self._stored)
        self.rows = build_rows(self._stored.content, self._session.profile, self._moves)
        self._fill(keep)

    def _read_held(self, job: Job, stored: StoredCv) -> int | None:
        if job.exported_path is None:
            return None

        return held_version(
            Path(job.exported_path),
            stored.manifest.plan_key,
            live=stored.version,
            cvs=self._session.deps.cvs,
        )

    def _busy(self) -> bool:
        """Whether a move is running on this CV, started now or before another
        was opened. Says so when it is."""
        plan_key = self._plan_key
        if plan_key is None or not self._reviser.busy(plan_key):
            return False
        self.notify("working… one change at a time")

        return True

    def revised(self, plan_key: str) -> None:
        """A move on ``plan_key`` ended; show the result if it is this CV."""
        if self.is_mounted and plan_key == self._plan_key:
            self._reload(self._cursor())

    def _fill(self, keep: int | None) -> None:
        assert self._stored is not None and self._job is not None
        lines = [
            look.role_line(self._job, self._stored),
            look.export_line(self._job, self._stored, self._held),
        ]
        if self.refusal is not None:
            lines.append(look.stale_line(self.refusal))
        self.query_one("#bar", Static).update(styled("\n".join(lines)))
        cv = self.query_one("#cv", OptionList)
        cv.clear_options()
        section = ""
        for index, row in enumerate(self.rows):
            if row.section != section and row.section in look.SECTION_TITLES:
                cv.add_option(Option("", disabled=True))  # air above every section
                cv.add_option(Option(look.heading(row.section), disabled=True))
            elif row.heading and row.section != "contact":
                cv.add_option(Option("", disabled=True))  # one blank line between entries
            section = row.section
            cv.add_option(Option(look.row_prompt(row), id=f"row-{index}"))
        self.select_row(min(keep or 0, len(self.rows) - 1))  # the new version may be shorter
        self._show_detail()

    def _forget(self) -> None:
        """Drop all that was read of a CV, so no key acts on the one before."""
        self.refusal = None
        self._stored = None
        self._moves = NO_MOVES
        self._held = None
        self.rows = ()
        self.query_one("#cv", OptionList).clear_options()

    def _show_refusal(self, message: str) -> None:
        self._forget()
        self.refusal = message
        self.query_one("#bar", Static).update(styled(f"[b {PALETTE['warning']}]no CV to show[/]"))
        self.query_one("#detail", Static).update(
            styled(f"{escape(message)}\n\n[b]R[/]  retry: put this posting back in the queue")
        )

    def _selected(self) -> tuple[int, Row] | None:
        option = self.query_one("#cv", OptionList).highlighted_option
        if option is None or option.id is None:
            return None
        index = int(option.id.removeprefix("row-"))

        return index, self.rows[index]

    def _cursor(self) -> int | None:
        """The row the cursor is on, to come back to after a reload."""
        selected = self._selected()

        return selected[0] if selected else None

    @property
    def _plan_key(self) -> str | None:
        return self._job.plan_key if self._job is not None else None

    def _option_index(self, row_index: int) -> int:
        return self.query_one("#cv", OptionList).get_option_index(f"row-{row_index}")

    def _show_detail(self) -> None:
        selected = self._selected()
        if selected is None or self._stored is None:
            return
        requirements = {r.id: r.text for r in self._stored.manifest.role.requirements}
        markup = detail_markup(selected[1], self._moves, requirements)
        self.query_one("#detail", Static).update(styled(markup))

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        self._show_detail()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        """``enter`` or a click on a line."""
        selected = self._selected()
        if selected is not None:
            open_link(self, selected[1].links, self._session.opener)

    # -- moves -------------------------------------------------------------

    def action_cursor(self, step: int) -> None:
        cv = self.query_one("#cv", OptionList)
        cv.action_cursor_down() if step > 0 else cv.action_cursor_up()

    def action_move(self, value: str) -> None:
        move = Move(value)
        selected = self._selected()
        if selected is None or self._stored is None:
            return
        if self._busy():
            return
        if self.refusal is not None:
            self.notify(self.refusal, severity="warning", markup=False)
            return
        target = self.target_for(selected[1])
        if target is None or move not in target.moves:
            self.notify(f"{move_label(move)} is not offered on this line", severity="warning")
            return
        if move not in TERM_MOVES:
            self._revise(Revision(target=target.target, move=move))
            return
        allowed = (
            target.phrases if move is Move.OMIT else target.terms.allowed if target.terms else ()
        )
        if len(allowed) == 1:
            self._revise(Revision(target=target.target, move=move, term=allowed[0]))
            return

        def chosen(term: str | None) -> None:
            if term is not None:
                self._revise(Revision(target=target.target, move=move, term=term))

        if not allowed:
            self.notify(f"nothing to choose for {move_label(move)}", severity="warning")
            return
        title = "omit" if move is Move.OMIT else "emphasize with"
        self.app.push_screen(TermPicker(allowed, title), chosen)

    def _revise(self, revision: Revision) -> None:
        plan_key = self._plan_key
        if plan_key is None or self._busy():
            return
        self._reviser.start(plan_key, revision)
        self.notify(f"{move_label(revision.move)}: asking the model…")

    def action_undo(self) -> None:
        self._step(undo_cv)

    def action_redo(self) -> None:
        self._step(redo_cv)

    def _step(self, call: Callable[..., StoredCv]) -> None:
        plan_key = self._plan_key
        if self._stored is None or plan_key is None or self._busy():
            return
        try:
            call(
                plan_key,
                deps=self._session.deps,
                profile_id=self._session.profile.profile_id,
            )
        except USER_ERRORS as exc:
            self.notify(str(exc), severity="warning", markup=False)
            return
        self._reload(self._cursor())

    # -- files -------------------------------------------------------------

    def action_export(self) -> None:
        if self._stored is None or self._job is None:
            return
        try:
            exported = export_job(
                self._job,
                profile=self._session.profile,
                deps=self._session.deps,
                out_dir=self._session.out_dir,
            )
            self._session.jobs.save(exported)
        except (HomeError, OSError) as exc:  # a missing drive, a full disk
            self.notify(f"not exported: {exc}", severity="error", markup=False)
            return
        except USER_ERRORS as exc:
            self.notify(str(exc), severity="warning", markup=False)
            return
        self._reload(self._cursor())
        self.post_message(QueueChanged())
        self.notify(f"exported v{exported.exported_version}")

    def action_open_pdf(self) -> None:
        if self._stored is None or self._job is None or self._job.plan_key is None:
            return
        exported = self._job.exported_path
        if exported and self._read_held(self._job, self._stored) == self._stored.version:
            self._session.opener.open(Path(exported))
            return
        path = self._session.deps.cvs.pdf_path(self._job.plan_key, self._stored.version)
        self._session.opener.open(path)

    def action_folder(self) -> None:
        if self._job is None:
            return
        if self._job.exported_path is None:
            self.notify("not exported yet, so there is no folder — press p to export")
            return
        self._session.opener.reveal(Path(self._job.exported_path))

    def action_posting(self) -> None:
        if self._job is not None:
            open_posting(self, self._job, self._session.opener)

    def action_retry(self) -> None:
        if self._job is None or self.refusal is None:
            return
        if self._job.state not in (JobState.READY, JobState.EXPORTED):
            return
        reason = hold_reason(self._session)
        if reason is not None:
            self.notify(reason, markup=False)
            return
        requeued = advance(
            self._job,
            JobState.QUEUED,
            plan_key=None,
            exported_version=None,
            exported_path=None,
            error=None,
        )
        self._session.jobs.save(requeued)
        self.notify("back in the queue")
        self.clear()
        self.post_message(QueueChanged())
        app = cast("LazyApplyApp", self.app)
        app.queue.kick()
        app.action_tab(Tab.DASHBOARD)
