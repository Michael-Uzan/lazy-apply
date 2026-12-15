"""The link line: leftover projects on one line, by name and link.

Real renderer, real parser, fictional projects. The line is a fact surface, so
what is asserted is where each name and URL came from, and that the page still
fits with it.
"""

from dataclasses import replace
from typing import Any

from lazyapply_core.compose.floor import apply_floor
from lazyapply_core.compose.link_line import fit_link_line, link_entries, reserve_link_line
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.compose.render.loop import FitResult, render_as_is, render_to_fit
from lazyapply_core.domain import CvBullet, CvEntry, Evidence, Link, SelectionPlan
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

    entries = link_entries(
        plan, shown={"Lazy Apply"}, profile=fit_fixtures_strong["profile"], evidence=evidence
    )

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

    entries = link_entries(plan, shown={"alpha", "Lazy Apply"}, profile=profile, evidence=evidence)

    assert "alpha" in promoted
    assert [entry.label for entry in entries] == ["beta"]


def test_a_project_in_the_plan_but_trimmed_off_the_page_is_on_the_line(fit_fixtures_strong) -> None:
    """Catches building the line from the plan rather than the page: the trim
    loop removes a whole project with its last bullet, and that project would
    then appear nowhere at all."""
    extra = _project("alpha")
    plan, evidence = _planned(fit_fixtures_strong, *extra)
    profile = fit_fixtures_strong["profile"]
    plan = apply_floor(plan, order=("alpha",), profile=profile, evidence=evidence)
    assert "alpha" in {p.position_id for p in plan.positions}

    entries = link_entries(plan, shown={"Lazy Apply"}, profile=profile, evidence=evidence)

    assert [entry.label for entry in entries] == ["alpha"]


def test_the_limit_cuts_the_tail(fit_fixtures_strong) -> None:
    """Catches a cap that keeps the wrong end: the lowest-ranked go first."""
    extra = (*_project("a"), *_project("b"), *_project("c"))
    plan, evidence = _planned(fit_fixtures_strong, *extra)
    plan = plan.model_copy(update={"project_order": ("c", "a", "b")})

    entries = link_entries(
        plan, shown=(), profile=fit_fixtures_strong["profile"], evidence=evidence, limit=2
    )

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


def _packed(profile: Any, content: Any) -> FitResult:
    """A page filled with experience bullets until one more would not fit."""
    current = render_as_is(profile, content)
    filler = CvBullet(text="Shipped a thing.", rank=0)
    while True:
        first, *rest = current.content.experience
        grown = first.model_copy(update={"bullets": (*first.bullets, filler)})
        bigger = current.content.model_copy(update={"experience": (grown, *rest)})
        attempt = render_as_is(profile, bigger)
        if attempt.violations:
            return current
        current = attempt


def test_a_full_page_gives_up_a_bullet_to_keep_the_line(content_fixtures) -> None:
    """Catches adding the line only after trimming: on a full page it would
    never fit, and a project the trim loop removed would be named nowhere."""
    profile = content_fixtures["profile"].model_copy(update={"hobbies": ""})
    packed = _packed(profile, content_fixtures["content"])
    entries = (CvEntry(label="Hlid", period="", detail="", links=(_link("Hlid"),)),)

    reserved = reserve_link_line(profile, packed.content, entries)
    fitted = render_to_fit(profile, reserved)

    assert fitted.violations == ()
    assert fitted.content.more_projects == entries
    assert fitted.trims >= 1
    assert fitted.rendered.page_count == 1


def test_a_project_trimmed_off_a_full_page_keeps_its_name(content_fixtures) -> None:
    """Catches a line that only reservation can make room for. No project was
    waiting when the line was reserved, so none was; the trim then removed a
    project, and the full page had no row left to name it in."""
    profile = content_fixtures["profile"].model_copy(update={"hobbies": ""})
    packed = _packed(profile, content_fixtures["content"])
    weak = CvEntry(
        label="Orchid",
        period="2021",
        detail="",
        links=(_link("Orchid"),),
        bullets=(CvBullet(text="Built a small triage bot.", rank=3),),
    )
    overfull = packed.content.model_copy(update={"projects": (*packed.content.projects, weak)})

    fitted = render_to_fit(profile, reserve_link_line(profile, overfull, ()))

    assert "Orchid" in [entry.label for entry in fitted.content.more_projects]
    assert fitted.violations == ()
    assert fitted.rendered.page_count == 1


def test_reserving_with_no_candidates_changes_nothing(content_fixtures) -> None:
    """Catches a reserved row for a line that will be empty: a page would lose
    a bullet to whitespace."""
    content = content_fixtures["content"]

    assert reserve_link_line(content_fixtures["profile"], content, ()) == content


def test_the_reservation_is_replaced_by_the_real_line(content_fixtures) -> None:
    """Catches a reserved line left on the page when the final line is empty:
    it would name projects that are already shown above it."""
    profile = content_fixtures["profile"]
    placeholder = (CvEntry(label="Stale", period="", detail=""),)
    content = content_fixtures["content"].model_copy(update={"more_projects": placeholder})
    previous = render_as_is(profile, content)

    fitted = fit_link_line(previous, ())

    assert fitted.content.more_projects == ()
    assert "Stale" not in fitted.html


def test_a_project_the_header_already_links_is_not_on_the_line(fit_fixtures_strong) -> None:
    """Catches repeating a project the reader can already reach from the
    header: the line is scarce room, and a second link to the same URL spends
    it on nothing."""
    header_url = "https://example.com/in-header"
    extra = (
        *_project("covered", links={"Code": "https://example.com/c", "App": header_url}),
        *_project("other", links={"Code": "https://example.com/o"}),
    )
    plan, evidence = _planned(fit_fixtures_strong, *extra)
    plan = plan.model_copy(update={"project_order": ("covered", "other")})
    profile = fit_fixtures_strong["profile"].model_copy(
        update={"links": (Link(label="Site", url=header_url),)}
    )

    entries = link_entries(plan, shown={"Lazy Apply"}, profile=profile, evidence=evidence)

    assert [entry.label for entry in entries] == ["other"]
