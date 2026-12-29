"""The picker behind ``a``: which template, which job or project, and a new project's name.

A modal of its own, not a form on the tab, because the choice happens before there is a story:
the form's shape is the template's, and the file it goes in is the job's or project's, so the
tab can only be drawn once both are known. The answer is a ``Pick``: the template, the file to
write and, for a file that does not exist yet, the front matter it starts with. Everything about
the file and its front matter is ``story_targets``; this module only asks.

Esc closes it at any step, so a wrong template is a keypress away from nothing, never a story.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, Literal

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from lazyapply_core.domain import Profile
from lazyapply_core.stories.templates import StoryTemplate, built_in_templates
from lazyapply_core.tui.profile.facts_menu import FieldError
from lazyapply_core.tui.profile.field_flags import BAD, ERROR_CLASS, clear_flags, flag
from lazyapply_core.tui.profile.story_targets import (
    Choice,
    new_project,
    position_choices,
    project_choices,
)

NEW_PROJECT = "+ new project"
"""The last row of the project list: a project that has no file yet."""

NO_POSITIONS = "add a position in the hard facts first (press f on the dashboard)"
"""Said when an employment template is picked and the profile has no job to put it under."""

_FIELDS = (
    ("name", "Name", "e.g. Habit Tracker"),
    ("year", "Year (optional)", "e.g. 2024"),
    ("tagline", "Tagline (optional)", "e.g. a tracker that works offline"),
    ("link", "Link (optional)", "e.g. github.com/you/project"),
)
"""The new-project form: the id suffix, the label and the example of each box."""

Step = Literal["template", "target"]


@dataclass(frozen=True)
class Pick:
    """What the picker decided: the template, the file to write and its front matter."""

    template: StoryTemplate
    target: Path
    front: dict[str, Any] | None
    """The front matter of a file that does not exist yet; ``None`` when the file does."""
    heading: str
    """The company or project the story goes under, for the form's context line."""


class TemplatePicker(ModalScreen["Pick | None"]):
    DEFAULT_CSS = f"""
    TemplatePicker {{ align: center middle; }}
    #pick-box {{
        width: 60; height: auto; max-height: 90%; padding: 1 2;
        border: round $c-warning; background: $c-side-panel;
    }}
    #pick-list {{ height: auto; max-height: 20; background: $c-side-panel; }}
    #pick-new {{ height: auto; }}
    #pick-box Input {{ background: $c-bars; }}
    #pick-box .{BAD} {{ border: tall $c-move-drop; }}
    #pick-box .{ERROR_CLASS} {{ color: $c-move-drop; }}
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "close", show=False)]

    def __init__(self, evidence_dir: Path, profile: Profile) -> None:
        super().__init__()
        self._dir = evidence_dir
        self._profile = profile
        self._step: Step = "template"
        self._templates = built_in_templates()
        self._rows: dict[int, Any] = {}
        self._chosen: StoryTemplate | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="pick-box"):
            yield Static(Text("Add a story"), id="pick-title")
            yield OptionList(id="pick-list")
            with Vertical(id="pick-new"):
                for key, label, example in _FIELDS:
                    yield Static(Text(label), classes="label")
                    yield Input(placeholder=example, compact=True, id=f"new-{key}")

    def on_mount(self) -> None:
        self.query_one("#pick-new").display = False
        self._fill_templates()

    def action_close(self) -> None:
        self.dismiss(None)

    # -- the steps -------------------------------------------------------------

    def _fill_templates(self) -> None:
        options: list[Option] = []
        self._rows = {}
        group = None
        for template in self._templates:
            if template.group != group:
                group = template.group
                options.append(Option(Text(group, style="bold"), disabled=True))
            self._rows[len(options)] = template
            options.append(Option(Text(template.name)))
        self._show(options, "Which kind of story?")

    def _fill_targets(self, template: StoryTemplate) -> None:
        if template.kind == "employment":
            choices = position_choices(self._dir, self._profile)
            if not choices:
                self.notify(NO_POSITIONS, markup=False)
                self.dismiss(None)
                return
        else:
            choices = project_choices(self._dir)
        self._rows = {index: choice for index, choice in enumerate(choices)}
        options = [Option(Text(choice.label)) for choice in choices]
        if template.kind != "employment":
            options.append(Option(Text(NEW_PROJECT)))
        self._chosen = template
        self._step = "target"
        self._show(options, "Which job?" if template.kind == "employment" else "Which project?")

    def _show(self, options: list[Option], title: str) -> None:
        listing = self.query_one("#pick-list", OptionList)
        listing.clear_options()
        listing.add_options(options)
        self.query_one("#pick-title", Static).update(Text(title))
        listing.display = True
        self.query_one("#pick-new").display = False
        listing.focus()
        listing.highlighted = next((i for i, row in enumerate(options) if not row.disabled), None)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        row = self._rows.get(event.option_index)
        if self._step == "template":
            if isinstance(row, StoryTemplate):
                self._fill_targets(row)
        elif isinstance(row, Choice):
            self._finish(row)
        else:
            self._ask_new_project()

    def _finish(self, choice: Choice) -> None:
        assert self._chosen is not None
        self.dismiss(Pick(self._chosen, choice.target, choice.front, choice.heading))

    def _ask_new_project(self) -> None:
        self.query_one("#pick-list").display = False
        self.query_one("#pick-new").display = True
        self.query_one("#pick-title", Static).update(Text("A new project"))
        self.query_one("#new-name", Input).focus()

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        await clear_flags(self.query_one("#pick-new"))
        typed = {key: self.query_one(f"#new-{key}", Input).value for key, _, _ in _FIELDS}
        made = new_project(self._dir, typed["name"], typed["year"], typed["tagline"], typed["link"])
        if isinstance(made, FieldError):
            flag(self.query_one(f"#new-{made.field}", Input), made.message)
            return
        self._finish(made)
