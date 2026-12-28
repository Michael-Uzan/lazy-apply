"""One CV, steered line by line: the review screen.

Behaviour only; how things look is ``look.py`` and the side panel is
``detail.py``. Every decision is the service's: the screen asks
``available_moves`` what each row offers, sends the chosen move to
``revise_cv``, and shows a refusal as the service's own sentence. A key that
the service did not offer on a row says so instead of appearing to work.

A move is a model call (up to a minute on Claude Code), so the app's
``Reviser`` runs it and the other keys that change this CV wait, even on a
screen opened meanwhile. Undo, redo and export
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
from typing import ClassVar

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
from lazyapply_core.tui.review import look
from lazyapply_core.tui.review.detail import MOVE_KEYS, detail_markup, move_label
from lazyapply_core.tui.review.rows import Row, build_rows
from lazyapply_core.tui.review.terms import TermPicker
from lazyapply_core.tui.reviser import Reviser
from lazyapply_core.tui.session import NO_EVIDENCE, Session, open_posting
from lazyapply_core.tui.theme import PALETTE, styled

KEY_HELP = (
    "s shorter  e emphasize  d other example  r regenerate  x drop  u undo  U redo\n"
    "p export  o open PDF  f open folder  l open posting  1-9 links  esc back"
)


class ReviewScreen(Screen[None]):
    DEFAULT_CSS = """
    ReviewScreen { background: $c-background; padding: 1 2; }
    #bar { height: auto; background: $c-bars; padding: 1 2; margin-bottom: 1; }
    #body { height: 1fr; }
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
        Binding("escape", "back", show=False),
        *(Binding(str(n), f"link({n})", show=False) for n in range(1, 10)),
    ]

    def __init__(self, session: Session, job: Job, reviser: Reviser) -> None:
        super().__init__()
        self._session = session
        self._job = job
        self._reviser = reviser
        self._stored: StoredCv | None = None
        self._moves = Moves(targets=(), suggestions=())
        self.rows: tuple[Row, ...] = ()
        self.refusal: str | None = None
        """Why this CV cannot be revised; with ``_stored`` None, why there is none."""
        self._held: int | None = None
        """The version the file in ``out/`` holds, read at each reload."""

    def compose(self) -> ComposeResult:
        yield Static(id="bar")
        with Horizontal(id="body"):
            yield OptionList(id="cv")
            with VerticalScroll(id="side") as side:
                side.border_title = "selected line"
                yield Static(id="detail")
        yield Static(KEY_HELP, id="keys")

    def on_mount(self) -> None:
        self._reload()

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
        job = self._session.jobs.get(self._job.job_id)
        self._job = job or self._job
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
            self._moves = Moves(targets=(), suggestions=())
            self.refusal = str(exc)
        self._held = self._read_held(self._stored)
        self.rows = build_rows(self._stored.content, self._session.profile, self._moves)
        self._fill(keep)

    def _read_held(self, stored: StoredCv) -> int | None:
        if self._job.exported_path is None:
            return None

        return held_version(
            Path(self._job.exported_path),
            stored.manifest.plan_key,
            live=stored.version,
            cvs=self._session.deps.cvs,
        )

    def _busy(self) -> bool:
        """Whether a move is running on this CV, started here or on an earlier
        screen. Says so when it is."""
        if self._job.plan_key is None or not self._reviser.busy(self._job.plan_key):
            return False
        self.notify("working… one change at a time")

        return True

    def revised(self, plan_key: str) -> None:
        """A move on ``plan_key`` ended; show the result if it is this CV."""
        if plan_key != self._job.plan_key:
            return
        selected = self._selected()
        self._reload(selected[0] if selected else None)

    def _fill(self, keep: int | None) -> None:
        assert self._stored is not None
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

    def _show_refusal(self, message: str) -> None:
        self.refusal = message
        self._stored = None
        self.rows = ()
        self.query_one("#cv", OptionList).clear_options()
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
        if self._job.plan_key is None or self._busy():
            return
        self._reviser.start(self._job.plan_key, revision)
        self.notify(f"{move_label(revision.move)}: asking the model…")

    def action_undo(self) -> None:
        self._step(undo_cv)

    def action_redo(self) -> None:
        self._step(redo_cv)

    def _step(self, call: Callable[..., StoredCv]) -> None:
        if self._stored is None or self._job.plan_key is None or self._busy():
            return
        keep = self._selected()
        try:
            call(
                self._job.plan_key,
                deps=self._session.deps,
                profile_id=self._session.profile.profile_id,
            )
        except USER_ERRORS as exc:
            self.notify(str(exc), severity="warning", markup=False)
            return
        self._reload(keep[0] if keep else None)

    # -- files -------------------------------------------------------------

    def action_export(self) -> None:
        if self._stored is None:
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
        keep = self._selected()
        self._reload(keep[0] if keep else None)
        self.notify(f"exported v{exported.exported_version}")

    def action_open_pdf(self) -> None:
        if self._stored is None or self._job.plan_key is None:
            return
        exported = self._job.exported_path
        if exported and self._read_held(self._stored) == self._stored.version:
            self._session.opener.open(Path(exported))
            return
        path = self._session.deps.cvs.pdf_path(self._job.plan_key, self._stored.version)
        self._session.opener.open(path)

    def action_folder(self) -> None:
        if self._job.exported_path is None:
            self.notify("not exported yet, so there is no folder — press p to export")
            return
        self._session.opener.reveal(Path(self._job.exported_path))

    def action_posting(self) -> None:
        open_posting(self, self._job, self._session.opener)

    def action_link(self, number: int) -> None:
        selected = self._selected()
        if selected is None or number > len(selected[1].links):
            return
        self._session.opener.url(str(selected[1].links[number - 1].url))

    def action_retry(self) -> None:
        if self.refusal is None or self._job.state not in (JobState.READY, JobState.EXPORTED):
            return
        if not self._session.evidence:
            self.notify(NO_EVIDENCE)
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
        queue = getattr(self.app, "queue", None)
        if queue is not None:
            queue.kick()
        self.app.pop_screen()

    def action_back(self) -> None:
        self.app.pop_screen()
