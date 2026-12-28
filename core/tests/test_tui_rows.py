"""CV content -> the review screen's rows, and a row -> its side panel."""

from __future__ import annotations

from pathlib import Path

import pytest

from lazyapply_core.compose.revise.terms import Suggestion
from lazyapply_core.domain import Move, Revision, Target, TargetKind
from lazyapply_core.service import Moves
from lazyapply_core.tui.review.detail import detail_markup
from lazyapply_core.tui.review.rows import Row, RowKind, build_rows
from service_fixtures import Started


@pytest.fixture
def started(seeded_cache: Path) -> Started:
    return Started(seeded_cache)


def _rows(started: Started) -> tuple[Row, ...]:
    stored = started.deps.cvs.get(started.key)
    assert stored is not None

    return build_rows(stored.content, started.fit.profile, started.moves())


def test_rows_follow_the_pdf_order(started: Started) -> None:
    """Catches rows grouped by kind or by source (profile rows first, then
    generated ones): the pane must read top to bottom like the PDF, or the
    owner cannot match a line on screen to a line on the page."""
    sections: list[str] = []
    for row in _rows(started):
        if not sections or sections[-1] != row.section:
            sections.append(row.section)

    assert sections == ["contact", "summary", "experience", "education", "projects", "hobbies"]


def test_profile_rows_are_facts_with_their_links(started: Started) -> None:
    """Catches a profile row offered as revisable (the service would refuse
    every move: these lines come from ``profile.json``, not a model), or the
    contact line's links dropped, which are what ``1``-``9`` open."""
    rows = _rows(started)
    contact = [row for row in rows if row.section == "contact"]
    profile = started.fit.profile

    assert all(row.kind is RowKind.FACT and row.spec == "" for row in contact)
    linked = {str(link.url) for row in contact for link in row.links}
    assert {str(link.url) for link in profile.links} <= linked
    assert any(row.text == profile.hobbies for row in rows if row.section == "hobbies")


def test_every_target_the_service_offers_has_a_row(started: Started) -> None:
    """Catches a target with no row (a move the owner could never reach) or
    a row given another target's spec, which would revise the wrong line."""
    rows = _rows(started)
    menu = started.moves()

    offered = [item.target.spec() for item in menu.targets]
    specs = [row.spec for row in rows if row.spec]
    assert sorted(specs) == sorted(offered)
    by_spec = {row.spec: row for row in rows}
    for item in menu.targets:
        if item.target.kind is not TargetKind.SUMMARY:
            assert by_spec[item.target.spec()].text == item.label


def test_an_emphasize_suggestion_names_its_term(started: Started) -> None:
    """Catches a suggestion badge that says only "emphasize": the term is
    the whole suggestion, and without it the owner has to guess which chip."""
    rows = _rows(started)
    summary = next(row for row in rows if row.kind is RowKind.SUMMARY)
    menu = started.moves()
    hint = Suggestion(
        revision=Revision(
            target=Target(kind=TargetKind.SUMMARY), move=Move.EMPHASIZE, term="graphql"
        ),
        reason="the posting asks for it and no line says it",
    )
    with_hint = Moves(targets=menu.targets, suggestions=(hint,))

    markup = detail_markup(summary, with_hint)

    assert "graphql" in markup.split("SUGGESTED", 1)[1]


def test_a_fact_row_says_where_it_comes_from(started: Started) -> None:
    """Catches a fact row whose panel offers moves, or gives no hint that
    the fix is in ``profile.json`` rather than on this screen."""
    contact = next(row for row in _rows(started) if row.section == "contact")

    markup = detail_markup(contact, started.moves())

    assert "profile.json" in markup
    assert "MOVES" not in markup


def test_a_link_line_name_shared_with_a_full_entry_takes_no_spec(started: Started) -> None:
    """Catches link-line rows matched to specs by label alone: a name that also
    heads a full entry would inherit that entry's DROP, and 'x' on the link
    line would drop the real project."""
    stored = started.deps.cvs.get(started.key)
    assert stored is not None
    full = stored.content.projects[0]
    twin = full.model_copy(update={"bullets": ()})
    content = stored.content.model_copy(update={"more_projects": (twin,)})

    rows = build_rows(content, started.fit.profile, started.moves())

    linked = [row for row in rows if row.detail == "named on the link line"]
    assert [row.spec for row in linked] == [""]
    assert linked[0].kind is RowKind.FACT


def test_an_education_row_shows_the_honours_the_pdf_prints(started: Started) -> None:
    """Catches a review screen that shows the bare degree while the PDF prints
    ``degree, honours``: the owner would approve a line they never saw."""
    stored = started.deps.cvs.get(started.key)
    assert stored is not None
    profile = started.fit.profile
    honoured = profile.model_copy(
        update={
            "education": tuple(
                item.model_copy(update={"honours": "cum laude"}) for item in profile.education
            )
        }
    )
    rows = build_rows(stored.content, honoured, started.moves())
    details = [row.detail for row in rows if row.section == "education" and row.heading]

    assert details
    assert all(detail.endswith(", cum laude") for detail in details)
