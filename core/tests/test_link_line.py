"""The link line: leftover projects on one line, by name and link.

Real renderer, real parser, fictional projects. The line is a fact surface, so
what is asserted is where each name and URL came from, and that the page still
fits with it.
"""

from dataclasses import replace
from typing import Any

from lazyapply_core.compose.floor import apply_floor
from lazyapply_core.compose.link_line import fit_link_line, link_entries
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.compose.render.loop import render_to_fit
from lazyapply_core.domain import CvEntry, Evidence, Link, SelectionPlan
from lazyapply_core.ingest.parser import parse_evidence


def _project(name: str, *, links: dict[str, str] | None = None) -> tuple[Evidence, ...]:
    front = ""
    if links:
        front = "links:\n" + "".join(f"  {label}: {url}\n" for label, url in links.items())
    markdown = (
        f"---\nkind: project\nname: {name}\n{front}---\n\n## Block\ntags: [rag]\n\nBuilt {name}.\n"
    )
    return parse_evidence(markdown, source_file=f"evidence/{name}.md")


def _planned(fit_fixtures_strong: dict[str, Any], *extra: Evidence) -> tuple[SelectionPlan, Any]:
    evidence = (*fit_fixtures_strong["evidence"], *extra)
    plan = build_plan(
        report=fit_fixtures_strong["report"],
        role=fit_fixtures_strong["role"],
        profile=fit_fixtures_strong["profile"],
        evidence=evidence,
    )
    return plan, evidence


def test_link_line_names_and_urls_come_only_from_evidence(fit_fixtures_strong) -> None:
    """Catches a line assembled from anything but evidence front matter: a
    name or URL that did not come from there is a fact nobody checked."""
    extra = (
        *_project("alpha", links={"Code": "https://example.com/alpha"}),
        *_project(
            "beta", links={"Code": "https://example.com/beta", "App": "https://beta.example"}
        ),
    )
    plan, evidence = _planned(fit_fixtures_strong, *extra)
    plan = plan.model_copy(update={"project_order": ("beta", "alpha")})

    entries = link_entries(plan, profile=fit_fixtures_strong["profile"], evidence=evidence)

    assert [entry.label for entry in entries] == ["beta", "alpha"]
    assert [str(link.url) for link in entries[0].links] == [
        "https://example.com/beta",
        "https://beta.example/",
    ]
    assert all(entry.bullets == () for entry in entries)


def test_a_project_already_on_the_page_is_not_on_the_line(fit_fixtures_strong) -> None:
    """Catches a line built from the whole ranking: a promoted project would
    appear as a full entry and again as a name below it."""
    extra = (*_project("alpha"), *_project("beta"))
    plan, evidence = _planned(fit_fixtures_strong, *extra)
    profile = fit_fixtures_strong["profile"]
    plan = apply_floor(plan, order=("alpha", "beta"), profile=profile, evidence=evidence)
    promoted = {p.position_id for p in plan.positions}

    entries = link_entries(plan, profile=profile, evidence=evidence)

    assert "alpha" in promoted
    assert [entry.label for entry in entries] == ["beta"]


def test_the_limit_cuts_the_tail(fit_fixtures_strong) -> None:
    """Catches a cap that keeps the wrong end: the lowest-ranked go first."""
    extra = (*_project("a"), *_project("b"), *_project("c"))
    plan, evidence = _planned(fit_fixtures_strong, *extra)
    plan = plan.model_copy(update={"project_order": ("c", "a", "b")})

    entries = link_entries(plan, profile=fit_fixtures_strong["profile"], evidence=evidence, limit=2)

    assert [entry.label for entry in entries] == ["c", "a"]


def test_a_project_without_links_prints_its_name_only(content_fixtures) -> None:
    """Catches an empty "()" or a dangling separator after a project that has
    nowhere to link to."""
    content = content_fixtures["content"].model_copy(
        update={"more_projects": (CvEntry(label="Bare", period="", detail=""),)}
    )

    html = assemble(content_fixtures["profile"], content)

    assert "Bare" in html
    assert "()" not in html
    assert "Bare (" not in html


def test_no_line_is_rendered_without_candidates(content_fixtures) -> None:
    """Catches an empty line element: a blank paragraph spends a body line the
    page may not have."""
    html = assemble(content_fixtures["profile"], content_fixtures["content"])

    assert '<p class="more-projects"' not in html


def test_a_single_link_makes_the_name_itself_the_link(content_fixtures) -> None:
    """Catches printing "Name (Code)" for a project with one link: the label
    and its only link say the same thing, and the extra words are what keep
    the line from holding more projects."""
    content = content_fixtures["content"].model_copy(
        update={
            "more_projects": (CvEntry(label="Hlid", period="", detail="", links=(_link("Hlid"),)),)
        }
    )

    html = assemble(content_fixtures["profile"], content)

    assert '<a href="https://example.com/hlid">Hlid</a>' in html
    assert "Hlid (" not in html


def test_a_second_link_follows_the_name_in_brackets(content_fixtures) -> None:
    """Catches dropping every link past the first: a project with a live App
    would lose the one link a reader most wants to click."""
    entry = CvEntry(
        label="Pokedex",
        period="",
        detail="",
        links=(_link("Pokedex"), Link(label="App", url="https://pokedex.example")),
    )
    content = content_fixtures["content"].model_copy(update={"more_projects": (entry,)})

    html = assemble(content_fixtures["profile"], content)

    assert (
        '<a href="https://example.com/pokedex">Pokedex</a> (<a href="https://pokedex.example/">App</a>)'
        in html
    )


def test_the_line_fits_the_page_and_its_urls_are_expected(content_fixtures) -> None:
    """Catches a link line whose URLs the link check does not expect: every
    CV that carries one would fail LINK_MISMATCH."""
    profile = content_fixtures["profile"]
    previous = render_to_fit(profile, content_fixtures["content"])
    entries = tuple(
        CvEntry(label=name, period="", detail="", links=(_link(name),)) for name in ("One", "Two")
    )

    fitted = fit_link_line(previous, entries)

    assert fitted.content.more_projects == entries
    assert fitted.violations == ()
    assert fitted.rendered.page_count == 1


def test_a_line_that_overflows_loses_its_tail_not_its_head(content_fixtures) -> None:
    """Catches dropping from the front: the best-fitting project would go
    first and the weakest would be the one left."""
    profile = content_fixtures["profile"]
    previous = render_to_fit(profile, content_fixtures["content"])
    names = [f"Project number {n} with a long name" for n in range(12)]
    entries = tuple(CvEntry(label=name, period="", detail="") for name in names)

    fitted = fit_link_line(previous, entries)

    kept = fitted.content.more_projects
    assert 0 < len(kept) < len(entries)
    assert kept == entries[: len(kept)]
    assert fitted.violations == ()


def test_a_line_that_cannot_fit_leaves_the_page_as_it_was(content_fixtures) -> None:
    """Catches a failure that returns a broken page: when not even the first
    name fits, the previous, valid render is the answer."""
    profile = content_fixtures["profile"]
    previous = render_to_fit(profile, content_fixtures["content"])
    huge = CvEntry(label="word " * 120, period="", detail="")

    fitted = fit_link_line(previous, (huge,))

    assert fitted == previous


def test_the_hobbies_dropped_by_the_loop_stay_dropped(content_fixtures) -> None:
    """Catches re-rendering with the original profile: a hobbies line the loop
    removed to fit would come back and the page would overflow or differ from
    the one that was checked."""
    profile = content_fixtures["profile"].model_copy(update={"hobbies": "Bouldering."})
    previous = render_to_fit(profile, content_fixtures["content"])
    previous = replace(previous, profile=previous.profile.model_copy(update={"hobbies": ""}))
    entries = (CvEntry(label="One", period="", detail=""),)

    fitted = fit_link_line(previous, entries)

    assert fitted.profile.hobbies == ""
    assert "Bouldering" not in fitted.html


def _link(name: str) -> Link:
    return Link(label="Code", url=f"https://example.com/{name.lower()}")
