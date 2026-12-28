"""What a story in the form is sent to be polished as. No screen and no model."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from evidence_fixtures import ANSWERS
from lazyapply_core.domain import Profile
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.ingest.words import Words
from lazyapply_core.stories.file import Story, stamped
from lazyapply_core.stories.templates import render, template_by_slug
from lazyapply_core.tui.profile.evidence_menu import Entry
from lazyapply_core.tui.profile.polish_flow import request_for
from service_fixtures import EXAMPLE


def _profile() -> Profile:
    return load_profile(EXAMPLE / "profile.json")


def _entry(group: str = "job", heading: str = "Northwind Trading") -> Entry:
    return Entry(group, heading, Path("x.md"), "T", "", None)  # type: ignore[arg-type]  # a literal


def test_a_hand_written_story_sends_its_paragraph_and_tags_in_the_main_field() -> None:
    """Catches a request built from empty answers for a story with no questions: the
    paragraph would be lost, and the tags with it."""
    story = Story("T", ("react", "figma"), "line one\nline two", None)

    request = request_for(story, _entry(), None, _profile())

    assert request.template.slug == "high-impact-work"
    assert request.answers == {"what you did": "line one line two", "tools": "react, figma"}
    assert request.job_title == "Senior Full-Stack Engineer"


def test_a_hand_edited_story_sends_the_edit_and_none_of_the_old_answers() -> None:
    """Catches old answers sent beside the edit: a number the owner corrected in the file
    would still count as something they said, and could come back in the draft."""
    fields = {"what it does": "synced 40 files", "what you built": "the sync", "tools": "React"}
    fields["who"] = "friends"
    words = Words("side-project", fields, "x", "y")
    story = Story("T", ("react", "sqlite"), "Synced\n14 files.", words)

    entry = _entry("project", "Lazy Apply")
    request = request_for(story, entry, None, _profile(), edited=True)

    assert request.template.slug == "side-project"
    assert request.answers == {"what you built": "Synced 14 files.", "tools": "react, sqlite"}
    assert request.job_title is None


def test_an_edit_undone_in_the_form_still_sends_the_paragraph() -> None:
    """Catches the two halves of the choice made from different stories: the file says
    edited, so the answers are left out, and what is typed matches the stamp again, so the
    paragraph was left out too. The model got an empty story, and an accept wrote it."""
    words = Words("high-impact-work", dict(ANSWERS), "")
    story = stamped(Story("T", ("react",), "Built it.", words))

    request = request_for(story, _entry(), None, _profile(), edited=True)

    assert request.answers == {"what you did": "Built it.", "tools": "react"}


def test_a_story_whose_template_is_gone_keeps_its_answers() -> None:
    """Catches a story judged by what is typed in its box and not by its file: the stamp no
    longer matches here, yet nobody was told that the old answers go."""
    words = Words("no-such-template", {"what you did": "the sync"}, "")
    story = replace(stamped(Story("T", (), "The sync.", words)), paragraph="The sync, joined.")

    request = request_for(story, _entry(), None, _profile())

    assert request.answers["what you did"] == "the sync\nThe sync, joined."


def test_a_story_with_questions_sends_its_answers_and_not_its_paragraph() -> None:
    """Catches the rendered (or polished) paragraph appended to the answers it was made
    from, which would say everything twice."""
    template = template_by_slug("high-impact-work")
    assert template is not None
    paragraph, tags = render(template, ANSWERS)
    story = stamped(Story("T", tags, paragraph, Words(template.slug, dict(ANSWERS), "")))

    request = request_for(story, _entry(), None, _profile())

    assert request.answers == ANSWERS


def _twice_at_northwind() -> Profile:
    profile = _profile()
    current = next(p for p in profile.positions if p.company == "Northwind Trading")
    older = current.model_copy(update={"title": "Junior Developer"})

    return profile.model_copy(update={"positions": (*profile.positions, older)})


def test_two_roles_at_one_company_take_the_role_the_file_names() -> None:
    """Catches the last position's title winning, often the oldest: "senior" would be
    refused for work done as a senior."""
    story = Story("T", (), "p", None)
    front = {"company": "Northwind Trading", "role": "Senior Full-Stack Engineer"}

    request = request_for(story, _entry(), None, _twice_at_northwind(), front)

    assert request.job_title == "Senior Full-Stack Engineer"


def test_two_roles_at_one_company_and_none_in_the_file_is_no_title() -> None:
    """Catches a guess between two roles, either way round."""
    story = Story("T", (), "p", None)

    request = request_for(story, _entry(), None, _twice_at_northwind())

    assert request.job_title is None
