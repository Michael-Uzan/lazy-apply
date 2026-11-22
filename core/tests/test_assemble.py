"""Profile + CvContent -> HTML.

Hard facts must appear byte-identically. The assembler is the last place they
can be corrupted before the PDF, so these tests assert on exact strings.
"""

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
    )


@pytest.fixture
def content() -> CvContent:
    return CvContent(
        summary="Engineer who ships grounded AI systems.",
        experience=(
            CvEntry(
                label="Northwind Trading",
                url=None,
                period="2022–present",
                detail="Senior Full-Stack Engineer",
                bullets=(CvBullet(text="Rebuilt the trading dashboard.", rank=0),),
            ),
        ),
        projects=(),
        hobbies="Bouldering, long-distance cycling.",
    )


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

    def test_hobbies_section_is_rendered_when_present(self, profile, content) -> None:
        html = assemble(profile, content)
        assert "Hobbies" in html
        assert "Bouldering, long-distance cycling." in html

    def test_hobbies_section_is_omitted_when_absent(self, profile, content) -> None:
        without = content.model_copy(update={"hobbies": None})
        assert "Hobbies" not in assemble(profile, without)


class TestStylesheet:
    def test_layout_constants_are_injected(self, profile, content) -> None:
        """The stylesheet is rendered from layout.py, never hand-written."""
        html = assemble(profile, content)
        assert "11.0pt" in html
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
