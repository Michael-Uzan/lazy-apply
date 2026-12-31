"""``p`` and ``u``: from the form to the polish screen or back to the owner's words, and to
the file.

The polish screen knows nothing of files, and the pane should not learn what a polish is, so
what joins them is here: what is sent (``request_for``), what an accept writes, and what ``u``
asks first.

Both work on what the form holds now, saved or not, and both write against the file as it was
read when the key was pressed. Reading it again at accept time would pass the fingerprint check
over an edit the owner made while the draft was on screen.

While either is open the pane is ``held``: it does not follow the files. A screen popping and
the terminal regaining focus both ask it to, and they ran between the write and the reread,
which called the owner's own save an outside change. The hold ends once the answer is dealt
with, and the files are looked at then, so it does not matter which Textual runs first.

A story with no questions (written or edited by hand) is sent with its paragraph in the
template's main field and its tags in the tags field, so an accepted polish loses neither. For
one edited in its file they stand in place of the old answers. Sending both was tried: a number the
owner had corrected in the file still counted as something they said, so the old one could come
back. The file changes only when something is accepted or saved.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from lazyapply_core.domain import Profile
from lazyapply_core.ingest.slug import slugify
from lazyapply_core.ingest.words import Words
from lazyapply_core.polish.answers import merged
from lazyapply_core.polish.request import PolishRequest, main_field
from lazyapply_core.stories.file import Story, StoryFile
from lazyapply_core.stories.polished import accept, own_words, polish_state
from lazyapply_core.stories.templates import StoryTemplate, render
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile import polish_menu
from lazyapply_core.tui.profile.evidence_form import template_for, template_of, unwrap
from lazyapply_core.tui.profile.evidence_menu import Entry
from lazyapply_core.tui.profile.evidence_writes import Refused, write_story
from lazyapply_core.tui.profile.polish_screen import Accepted, PolishScreen
from lazyapply_core.tui.profile.template_picker import Pick
from lazyapply_core.tui.tabs.bar import TypingChanged

if TYPE_CHECKING:
    from lazyapply_core.tui.profile.evidence_pane import EvidencePane

USE_OWN_QUESTION = "use your own words? the polished text is lost"
"""Asked before ``u`` writes: a draft is not kept anywhere once it is replaced."""

ALREADY_OWN = "this story already uses your own words"
"""Said by ``u`` on a story that holds no polish."""


def request_for(
    story: Story,
    entry: Entry | None,
    pick: Pick | None,
    profile: Profile,
    front: dict[str, Any] | None = None,
    edited: bool = False,
) -> PolishRequest:
    """What to send for ``story``, the form's own reading of the story ``entry`` or ``pick``
    stands for. A story in a job carries the title held there: the one its file's ``front``
    matter names, else the company's only position. ``edited`` says the file's text was changed
    outside, which ``story`` cannot tell: typing in its one box breaks the stamp as well."""
    if pick is not None:
        group = "job" if pick.template.kind == "employment" else "project"
        heading = pick.heading
    else:
        assert entry is not None, "a story is in a file or has a place picked for it"
        group, heading = entry.group, entry.heading
    template = template_for(story, group)
    answers: dict[str, str] = {}
    if story.words is not None and not edited:
        answers = dict(story.words.fields)
    if edited or template_of(story) is None:
        answers = _with_paragraph(answers, story, template)
    job_title = _job_title(profile, heading, front) if group == "job" else None

    return PolishRequest(template=template, title=story.title, answers=answers, job_title=job_title)


async def polish(pane: EvidencePane) -> None:
    """``p``: polish the story in the form, and write it if the draft is accepted."""
    if pane.held:
        return
    story = await pane.typed_story()
    if story is None:
        return
    tab = pane.tab
    pick, entry, story_file = tab.pending, tab.entry, tab.story_file
    if pick is not None:
        path, front = pick.target, pick.front
    else:
        assert story_file is not None, "a story with no place picked was read from a file"
        path, front = story_file.path, story_file.front
    request = request_for(story, entry, pick, pane.profile(), front, tab.edited)

    def take(accepted: Accepted) -> str | None:
        words = Words(request.template.slug, accepted.answers, "")
        drafted = accept(Story(request.title, (), "", words), accepted.paragraph, accepted.tags)
        refused = _write(drafted, pick, entry, story_file)

        return refused.message if refused is not None else None

    async def closed(answers: dict[str, str] | None) -> None:
        try:
            if answers is None:
                await pane.settle(path, request.title)
            elif answers != request.answers:
                await tab.fill(answers)
        finally:
            pane.held = False
        await pane.check_files()
        pane.post_message(TypingChanged())  # what was typed on the polish went with it

    deps, background = pane.models()
    kept = polish_menu.KEPT_EDIT if tab.edited else polish_menu.KEPT
    screen = PolishScreen(request, background=background, deps=deps, accept=take, kept=kept)
    pane.held = True
    await pane.app.push_screen(screen, closed)


async def use_own_words(pane: EvidencePane) -> None:
    """``u``: ask, then write the story as its answers make it, without the polish."""
    if pane.held:
        return
    story = await pane.typed_story()
    if story is None:
        return
    if polish_state(story) == "own":
        pane.say(ALREADY_OWN)
        return
    template = template_of(story)
    if template is None:
        name = story.words.template if story.words is not None else ""
        pane.say(f"template '{name}' not found; nothing was changed")
        return
    entry, story_file = pane.tab.entry, pane.tab.story_file

    async def answered(yes: bool | None) -> None:
        refused = None
        try:
            if yes:
                refused = await _go_back(pane, story, template, entry, story_file)
        finally:
            pane.held = False
        await pane.check_files()
        # After the files: following an outside edit redraws the form and clears the line.
        if refused is not None:
            await pane.refuse(refused.message, refused.field)

    pane.held = True
    await pane.app.push_screen(Confirm(USE_OWN_QUESTION), answered)


async def _go_back(
    pane: EvidencePane,
    story: Story,
    template: StoryTemplate,
    entry: Entry | None,
    story_file: StoryFile | None,
) -> Refused | None:
    """Write the story in the owner's words and show it; or why it was not written."""
    assert story_file is not None, "only a story read from a file can hold a polish"
    refused = _write(own_words(story, template), None, entry, story_file)
    if refused is None:
        await pane.settle(story_file.path, story.title)

    return refused


def _write(
    story: Story, pick: Pick | None, entry: Entry | None, story_file: StoryFile | None
) -> Refused | None:
    """``write_story``, with whatever it lets through turned into a refusal too: these writes
    run inside a callback, where an error would close the app and the draft with it."""
    try:
        refused = write_story(story, pick=pick, entry=entry, story_file=story_file)
    except Exception as exc:
        refused = Refused(f"not saved: {type(exc).__name__}: {exc}", None)

    return refused


def _with_paragraph(
    answers: dict[str, str], story: Story, template: StoryTemplate
) -> dict[str, str]:
    result = merged(answers, main_field(template), unwrap(story.paragraph))
    tags_field = next((each for each in template.fields if each.use == "tags"), None)
    if tags_field is None:
        return result
    _, held = render(template, result)
    known = {tag.casefold() for tag in held}
    missing = [tag for tag in story.tags if tag.casefold() not in known]

    return merged(result, tags_field, ", ".join(missing))


def _job_title(profile: Profile, company: str, front: dict[str, Any] | None) -> str | None:
    """The role the file names; else the title of the one position at ``company``, matched as
    job files are, by slug. Two positions there and no role named is no title: the title says
    how senior the owner was, and a guess would refuse or support the wrong words."""
    role = str((front or {}).get("role") or "").strip()
    if role:
        return role
    try:
        slug = slugify(company)
    except ValueError:
        return None
    titles = [each.title for each in profile.positions if slugify(each.company) == slug]

    return titles[0] if len(titles) == 1 else None
