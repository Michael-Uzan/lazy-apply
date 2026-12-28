"""Profile + CvContent -> HTML.

Hard facts must appear byte-identically. The assembler is the last place they
can be corrupted before the PDF, so these tests assert on exact strings.
"""

import re

import pytest

from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.domain import (
    CvBullet,
    CvContent,
    CvEntry,
    Education,
    Link,
    Position,
    Profile,
)


@pytest.fixture
def profile() -> Profile:
    return Profile(
        profile_id="dana-levi",
        name="Jane Doe",
        headline="Full-Stack Engineer",
        location="Tel Aviv",
        email="jane@example.com",
        phone="052-5555555",
        links=(Link(label="Github", url="https://github.com/janedoe"),),
        education=(
            Education(
                degree="B.Sc, Computer Science",
                institution="Technion",
                graduated="2018-06",
                url=None,
            ),
        ),
        positions=(
            Position(
                company="Northwind Trading",
                title="Senior Full-Stack Engineer",
                start="2022-03",
                end="present",
                url=None,
            ),
        ),
        stack=("python", "react"),
        hobbies="Bouldering, long-distance cycling.",
    )


@pytest.fixture
def content() -> CvContent:
    return CvContent(
        summary="Engineer who ships grounded AI systems.",
        experience=(
            CvEntry(
                label="Northwind Trading",
                url=None,
                period="2022 - present",
                detail="Senior Full-Stack Engineer",
                bullets=(CvBullet(text="Rebuilt the trading dashboard.", rank=0),),
            ),
        ),
        projects=(),
    )


def line(html: str, css_class: str) -> str:
    """The text of the first ``<p>`` or ``<li>`` with that class, tags gone.

    Asserting on the *whole* line rather than on substrings is the point. The
    three defects this guards against -- a leading "| " where an empty phone
    used to be, a missing location, a raw "2018-06" -- are all invisible to a
    substring check, and two of them are defects of what sits *between* the
    facts rather than of the facts themselves.
    """
    block = re.search(rf'<(p|li) class="{css_class}">(.*?)</\1>', html, re.S)
    assert block is not None, f"no <p> or <li> with class={css_class!r} in the document"
    return " ".join(re.sub(r"<[^>]+>", "", block.group(2)).split())


class TestContactLine:
    def test_every_contact_field_appears_once_separated_by_pipes(self, profile, content) -> None:
        assert line(assemble(profile, content), "contact") == (
            "jane@example.com | 052-5555555 | Github"
        )

    def test_the_email_comes_first(self, profile, content) -> None:
        """The contact line's job is to be replied to. Catches an order
        inherited from the Profile's field order rather than chosen."""
        assert line(assemble(profile, content), "contact").startswith("jane@example.com")

    def test_the_location_is_not_on_the_page(self, profile, content) -> None:
        """It was briefly rendered, on the grounds that profile.json carried
        it and nothing printed it. The reference CV has no location line, and
        a field existing is not a reason to print it. Catches it drifting
        back in, which is exactly how it arrived the first time."""
        assert "Tel Aviv" not in assemble(profile, content)

    def test_the_location_is_still_a_hard_fact(self, profile) -> None:
        """Absent from the page, present in the prompt -- it answers questions
        about relocation and work eligibility. Catches a "fix" that deletes
        the field rather than stops rendering it."""
        from lazyapply_core.evaluate.render import render_facts

        assert "Tel Aviv" in render_facts(profile)

    def test_an_absent_phone_leaves_no_orphan_separator(self, profile, content) -> None:
        """``Profile.phone`` defaults to "" and the example profile has none,
        so this was the shipped preview: the template printed the phone
        unconditionally and the line opened with a stray "| ".

        Equality, not ``not line.startswith("|")``: the weaker check also
        passes an implementation that drops the phone -- or every separator --
        which is why the test above exists beside this one.
        """
        without = profile.model_copy(update={"phone": ""})
        assert line(assemble(without, content), "contact") == "jane@example.com | Github"

    def test_a_profile_with_no_links_still_has_no_trailing_separator(
        self, profile, content
    ) -> None:
        """The links loop appended the last items, so an empty ``links`` is
        the only way to catch a separator orphaned at the *end* rather than
        the start."""
        bare = profile.model_copy(update={"links": (), "phone": ""})
        assert line(assemble(bare, content), "contact") == "jane@example.com"


class TestDateConventions:
    def test_education_uses_the_same_date_convention_as_experience(self, profile, content) -> None:
        """One page showed "2018-06" under Education and "2022-present" under
        Experience -- two conventions for the same profile's dates. Years win:
        the month a degree was awarded is not something an employer reads.

        Both lines are asserted, and by equality. ``"2018" in html`` would
        pass unchanged on the raw "2018-06"; pinning only the education line
        would not notice a ``| year`` filter applied to ``period`` as well,
        flattening "2022 - present" to "2022".
        """
        html = assemble(profile, content)
        assert line(html, "entry-head") == (
            "Northwind Trading | 2022 - present | Senior Full-Stack Engineer"
        )
        education = re.split(r"<h2>Education</h2>", html)[1]
        assert line(education, "entry-head") == "Technion | 2018 | B.Sc, Computer Science"


class TestHonours:
    def test_honours_follow_the_degree(self, profile: Profile, content: CvContent) -> None:
        """Catches honours stored but never printed: the CV is the one place
        the candidate wants them seen."""
        honoured = profile.education[0].model_copy(update={"honours": "cum laude"})
        html = assemble(profile.model_copy(update={"education": (honoured,)}), content)
        education = re.split(r"<h2>Education</h2>", html)[1]

        assert (
            line(education, "entry-head") == "Technion | 2018 | B.Sc, Computer Science, cum laude"
        )

    def test_no_honours_adds_no_comma(self, profile: Profile, content: CvContent) -> None:
        """Catches a template that prints the comma unconditionally and leaves
        ``B.Sc, Computer Science,`` on every CV without honours."""
        education = re.split(r"<h2>Education</h2>", assemble(profile, content))[1]

        assert line(education, "entry-head") == "Technion | 2018 | B.Sc, Computer Science"


class TestHardFacts:
    def test_name_appears_verbatim(self, profile, content) -> None:
        assert "Jane Doe" in assemble(profile, content)

    def test_phone_and_email_appear_verbatim(self, profile, content) -> None:
        html = assemble(profile, content)
        assert "052-5555555" in html
        assert "jane@example.com" in html

    def test_education_is_rendered_from_the_profile_not_the_content(self, profile, content) -> None:
        """Nothing in CvContent describes education. It can only come from
        profile.json, which is exactly the guarantee."""
        assert "B.Sc, Computer Science" in assemble(profile, content)
        assert "Technion" in assemble(profile, content)


class TestTailoredContent:
    def test_summary_is_rendered(self, profile, content) -> None:
        assert "Engineer who ships grounded AI systems." in assemble(profile, content)

    def test_bullets_are_rendered(self, profile, content) -> None:
        assert "Rebuilt the trading dashboard." in assemble(profile, content)

    def test_hobbies_cannot_be_written_by_the_composer(self, content) -> None:
        """Hobbies are verbatim from ``profile.json``, like education.

        ``CvContent`` carried a ``hobbies`` field with no profile source
        behind it, which made a composer the only thing that could ever fill
        it -- strictly worse than the employer/date case, which at least has
        something to copy and verify against. Structural absence is the
        guarantee: with no field, the template cannot render a generated one.
        """
        assert "hobbies" not in CvContent.model_fields


class TestProjectHeading:
    def test_a_project_with_no_dates_has_no_doubled_separator(self, profile, content) -> None:
        """Catches a template that prints the period's separator whether or not
        there is a period. An undated sample then reads "Lazy Apply | | Code"."""
        undated = CvEntry(
            label="Lazy Apply",
            url=None,
            period="",
            detail="",
            links=(Link(label="Code", url="https://example.com/repo"),),
            bullets=(CvBullet(text="A grounded RAG CV builder.", rank=0),),
        )
        html = assemble(profile, content.model_copy(update={"projects": (undated,)}))
        projects = html.split("<h2>Projects</h2>")[1]

        assert line(projects, "entry-head") == "Lazy Apply | Code"

    def _heading(self, profile, content, **update) -> str:
        entry = CvEntry(
            label="Pokedex",
            url=None,
            links=(
                Link(label="Code", url="https://example.com/repo"),
                Link(label="App", url="https://example.com/app"),
            ),
            bullets=(CvBullet(text="A catalogue.", rank=0),),
            **{"period": "", "detail": "", **update},
        )
        html = assemble(profile, content.model_copy(update={"projects": (entry,)}))
        return line(html.split("<h2>Projects</h2>")[1], "entry-head")

    def test_links_come_first_then_year_then_tagline_and_ai(self, profile, content) -> None:
        """Catches the old order, which put the period before the links: the
        reader meets a year where they expect the Code and App links."""
        heading = self._heading(
            profile, content, period="2025", detail="full-stack web app", ai="No AI"
        )
        assert heading == "Pokedex | Code | App | 2025 | full-stack web app (No AI)"

    def test_an_ai_tag_with_no_tagline_stands_alone(self, profile, content) -> None:
        """Catches a template that wraps the tag in parentheses around nothing
        or drops it when there is no tagline to hang it on."""
        heading = self._heading(profile, content, period="2025", ai="Agentic AI")
        assert heading == "Pokedex | Code | App | 2025 | (Agentic AI)"

    def test_a_tagline_with_no_ai_tag_has_no_empty_parentheses(self, profile, content) -> None:
        """Catches printing "()" for a project nobody classified."""
        heading = self._heading(profile, content, detail="full-stack web app")
        assert heading == "Pokedex | Code | App | full-stack web app"


class TestHobbies:
    def test_the_section_is_rendered_from_the_profile(self, profile, content) -> None:
        html = assemble(profile, content)
        assert "Hobbies" in html
        assert "Bouldering, long-distance cycling." in html

    def test_the_section_is_omitted_when_the_profile_has_none(self, profile, content) -> None:
        """``Profile.hobbies`` defaults to "", so an absent one must not leave
        a bare "Hobbies" heading over nothing -- the same dangling-heading bug
        ``trim.py`` avoids for an employer whose last bullet goes."""
        without = profile.model_copy(update={"hobbies": ""})
        assert "Hobbies" not in assemble(without, content)


class TestStylesheet:
    def test_layout_constants_are_injected(self, profile, content) -> None:
        """The stylesheet is rendered from layout.py, never hand-written."""
        html = assemble(profile, content)
        assert "10.0pt" in html
        assert "Arial" in html

    def test_output_is_a_complete_document(self, profile, content) -> None:
        html = assemble(profile, content)
        assert html.lstrip().startswith("<!doctype html>")
        assert "</html>" in html


class TestEscaping:
    def test_angle_brackets_in_prose_are_escaped(self, profile, content) -> None:
        """A bullet is model output. It must never be able to inject markup."""
        hostile = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(
                        update={"bullets": (CvBullet(text="Shipped <script>x</script>", rank=0),)}
                    ),
                )
            }
        )
        html = assemble(profile, hostile)
        assert "<script>" not in html
        assert "&lt;script&gt;" in html


class TestBulletBudgets:
    def test_a_project_bullet_renders_its_own_budget_name(self, profile, content) -> None:
        """Catches the hard-coded ``data-budget="bullet"`` in the template:
        without the fix the two strings below are absent and the project
        what/how budgets can never fire."""
        with_project = content.model_copy(
            update={
                "projects": (
                    CvEntry(
                        label="Lazy Apply",
                        url=None,
                        period="2026 - present",
                        detail="",
                        links=(Link(label="Code", url="https://example.com/repo"),),
                        bullets=(
                            CvBullet(
                                text="A grounded RAG CV builder.", rank=0, budget="project_what"
                            ),
                            CvBullet(
                                text="Qdrant, Voyage and LangGraph.", rank=1, budget="project_how"
                            ),
                        ),
                    ),
                )
            }
        )

        html = assemble(profile, with_project)

        assert 'data-budget="project_what"' in html
        assert 'data-budget="project_how"' in html

    def test_an_experience_bullet_still_renders_the_bullet_budget(self, profile, content) -> None:
        """The counterpart: catches a template that reads the field but drops
        the default, which would leave every employment bullet unbudgeted."""
        assert 'data-budget="bullet"' in assemble(profile, content)


def test_the_committed_example_profile_renders_the_full_contact_line() -> None:
    """The example profile is the demo, and three of its fields have gone
    missing one at a time: no company URLs, so every employer rendered black;
    no phone, so the contact line was four items; no website, so it was four
    again. Each was invisible until a page was looked at by eye.

    Pinned against the committed file rather than a fixture, because a
    fixture cannot notice the file losing a field.
    """
    from lazyapply_core.config import REPO_ROOT
    from lazyapply_core.ingest.profile import load_profile

    profile = load_profile(REPO_ROOT / "data/example/profile.json")
    html = assemble(profile, CvContent(summary="A summary."))

    assert line(html, "contact") == (
        "dana.levi@example.com | 054-555-0137 | LinkedIn | GitHub | Website"
    )
    assert all(position.url for position in profile.positions)
    assert all(school.url for school in profile.education)
