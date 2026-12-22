"""The render/measure/trim cycle, against a real renderer.

This is the first test in the project that exercises WeasyPrint end to end.
It is still offline and still needs no API key.

Two bullet texts, because the loop treats them differently and has to. ``SHORT``
is one rendered line, comfortably inside ``BUDGET["bullet"]``, so a page full of
them overflows only by *count* -- the one thing dropping a bullet can fix.
``LONG`` is seven lines on its own, so it breaks its own element budget, which
no number of drops can shrink. A fixture that used one text for both situations
would make a loop that discriminates between them indistinguishable from one
that does not.
"""

from collections.abc import Sequence

import pytest

from lazyapply_core.compose.floor import FILL_RANK
from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.compose.render.loop import expected_urls, render_to_fit
from lazyapply_core.compose.render.trim import TRIM_LIMIT
from lazyapply_core.compose.render.weasy import render_pdf
from lazyapply_core.domain import (
    CvBullet,
    CvContent,
    CvEntry,
    Link,
    Position,
    Profile,
    ViolationKind,
)

LONG = (
    "A deliberately long placeholder bullet written to consume several lines "
    "of the page so that the trim loop has something real to remove, repeated "
    "until the document cannot possibly fit on a single A4 page. "
) * 3
"""Eight rendered lines, against a ``bullet`` budget of three. Over budget on
its own, so trimming other bullets can never make this one legal."""

SHORT = "Shipped the trading dashboard and measured the result."
"""One rendered line -- inside the per-bullet budget, so a document built from
these can only ever be too *long*, never too tall in one element."""

PAGEFUL = 49
"""The most ``SHORT`` bullets that still fit one page, measured on this machine
with the profile fixture below. Like ``test_weasy.py``'s wrap width, this is a
real measurement rather than arithmetic: 49 renders one page, 50 renders two.

Re-measure it whenever the stylesheet moves. It has already moved three
times in one session -- 45, then 52 when line spacing was read as single,
then 43 once spacing went back to 1.15 and the lists gained their 10pt
margins, then 49 when the body dropped from 11pt to 10pt. A page budget that
shifted unnoticed is a trim loop trimming against the wrong page, which is
the whole reason this constant is pinned rather than computed.

Dropping ``BLOCK_SPACE_PT`` from 10pt to 9pt left it at 43, and the
measurement is worth keeping for what it says about the fixture: this CV has
two spaced blocks (the summary and one entry head), so the change buys 2pt
against an 11.5pt line. A realistic CV has nine such blocks, which is where
the same 1pt buys back the line that mattered."""


@pytest.fixture
def profile() -> Profile:
    return Profile(
        profile_id="dana-levi",
        name="Jane Doe",
        headline="Full-Stack Engineer",
        location="Tel Aviv",
        email="jane@example.com",
        phone="052-5555555",
    )


def cv(n: int, *, text: str = SHORT, ranks: Sequence[int] | None = None) -> CvContent:
    """``n`` bullets of ``text``, ranked ``0..n-1`` by default -- i.e. rank
    equals document position. That default is fine for "does the loop trim at
    all," but it can't tell a rank-driven drop from a position-driven one;
    pass ``ranks`` explicitly (see ``TestTrims.test_rank_not_position...``)
    whenever the point of the test is which bullets survive."""
    values = ranks if ranks is not None else range(n)
    return CvContent(
        summary="A summary.",
        experience=(
            CvEntry(
                label="Northwind Trading",
                period="2022 - present",
                detail="Senior Full-Stack Engineer",
                bullets=tuple(CvBullet(text=text, rank=r) for r in values),
            ),
        ),
    )


class TestFits:
    def test_content_that_already_fits_is_not_trimmed(self, profile) -> None:
        content = CvContent(
            summary="A summary.",
            experience=(
                CvEntry(
                    label="Northwind Trading",
                    period="2022 - present",
                    detail="Senior Full-Stack Engineer",
                    bullets=(CvBullet(text="Shipped the dashboard.", rank=0),),
                ),
            ),
        )
        result = render_to_fit(profile, content)
        assert result.trims == 0
        assert result.rendered.page_count == 1
        assert result.violations == ()


class TestHobbies:
    def test_hobbies_go_before_any_bullet(self, profile) -> None:
        """Catches trimming evidence while a hobbies line is still taking up
        the room it needed."""
        crowded = profile.model_copy(update={"hobbies": "Bouldering."})

        result = render_to_fit(crowded, cv(PAGEFUL))

        assert (result.trims, result.violations) == (0, ())
        assert "Hobbies" not in result.html

    def test_hobbies_stay_when_there_is_room(self, profile) -> None:
        """Catches dropping the section on every CV."""
        roomy = profile.model_copy(update={"hobbies": "Bouldering."})

        result = render_to_fit(roomy, cv(3))

        assert "Hobbies" in result.html


class TestExtraProjects:
    def test_an_added_project_is_trimmed_before_hobbies_or_real_bullets(self, profile) -> None:
        """Catches the floor's project costing the page what the plan asked for.
        Measured on a real CV: the hobbies line, a job's line and a real bullet
        all went to make room for a project that was then trimmed anyway."""
        crowded = profile.model_copy(update={"hobbies": "Bouldering."})
        real = cv(PAGEFUL - 14, ranks=[1] * (PAGEFUL - 14))
        extra = CvEntry(
            label="Atlas",
            period="",
            detail="",
            bullets=tuple(CvBullet(text=SHORT, rank=FILL_RANK) for _ in range(20)),
        )
        page = real.model_copy(update={"projects": (extra,)})

        result = render_to_fit(crowded, page)

        assert result.violations == ()
        assert "Hobbies" in result.html
        assert len(result.content.experience[0].bullets) == PAGEFUL - 14
        assert result.trims == 0

    def test_a_project_with_no_room_at_all_is_named_on_the_link_line(self, profile) -> None:
        """Catches the project vanishing when every bullet goes: the floor's
        promise on a full page is its name, not its prose."""
        extra = CvEntry(
            label="Atlas",
            period="",
            detail="",
            bullets=(CvBullet(text=SHORT, rank=FILL_RANK),),
        )
        page = cv(PAGEFUL, ranks=[1] * PAGEFUL).model_copy(update={"projects": (extra,)})

        result = render_to_fit(profile, page)

        assert result.violations == ()
        assert result.content.projects == ()
        assert [entry.label for entry in result.content.more_projects] == ["Atlas"]


class TestTrims:
    def test_an_overstuffed_cv_is_trimmed_down_to_one_page(self, profile) -> None:
        """The headline capability: over one page in, one clean page out.

        ``violations == ()`` is the assertion that does the work. Without it
        the test is green on the give-up path too -- a loop that burns every
        render and returns a *failed* attempt still has ``page_count == 1``
        and ``trims > 0`` whenever the overflow was bullet count. That is
        exactly how this test was passing while the function was failing.
        """
        result = render_to_fit(profile, cv(PAGEFUL + 3))
        assert result.rendered.page_count == 1
        assert result.trims > 0
        assert result.violations == ()

    def test_a_violation_trimming_cannot_shrink_is_reported_immediately(self, profile) -> None:
        """One over-long bullet is a rewrite request, not a trim request.

        Five ``LONG`` bullets fit one page as they are, but each one is eight
        lines against a budget of three. No drop shortens an element, so the
        loop must say so on the first render rather than spending four more
        on a violation it cannot affect.

        The count is five rather than six because the stylesheet changed: at
        1.15 line spacing a sixth ``LONG`` bullet spills onto a second page,
        which would add a ``PAGE_COUNT`` violation and turn this into a test
        of two things at once.

        ``trims == 0`` is what makes this a real test: asserting only that the
        result carries a ``LINE_BUDGET`` violation would pass the old loop too,
        which reported the same violation after five wasted renders.
        """
        result = render_to_fit(profile, cv(5, text=LONG))
        assert result.trims == 0
        assert {v.kind for v in result.violations} == {ViolationKind.LINE_BUDGET}
        assert len(result.violations) == 5  # one per over-long bullet, all still present

    def test_an_unfixable_violation_wins_even_beside_a_fixable_one(self, profile) -> None:
        """Ten ``LONG`` bullets overflow the page *and* break the per-bullet
        budget, so the render reports both kinds at once.

        This is what separates "return unless every violation is trimmable"
        from the weaker "trim if any violation is trimmable": the latter would
        see the ``PAGE_COUNT`` entry, trim five times, and still end on the
        same ``LINE_BUDGET`` report. The strict rule stops at the first render
        because no amount of trimming makes a seven-line bullet legal.
        """
        result = render_to_fit(profile, cv(10, text=LONG))
        kinds = {v.kind for v in result.violations}
        assert kinds == {ViolationKind.PAGE_COUNT, ViolationKind.LINE_BUDGET}
        assert result.trims == 0

    def test_the_lowest_ranked_bullets_are_the_ones_removed(self, profile) -> None:
        result = render_to_fit(profile, cv(PAGEFUL + 3))
        ranks = [b.rank for b in result.content.all_bullets]
        assert len(ranks) == PAGEFUL
        assert ranks == sorted(ranks)
        assert ranks[0] == 0

    def test_rank_not_position_decides_what_survives(self, profile) -> None:
        """``cv()``'s default ranks equal document position, so a
        drop-the-last-bullet implementation would pass the test above
        unchanged -- rank and position point the same way there. Moving the
        three weakest ranks to the *front* of the document breaks that tie:
        only an implementation that actually reads ``rank`` drops them.
        """
        weakest_first = [PAGEFUL + 2, PAGEFUL + 1, PAGEFUL, *range(PAGEFUL)]
        result = render_to_fit(profile, cv(PAGEFUL + 3, ranks=weakest_first))
        surviving = sorted(b.rank for b in result.content.all_bullets)
        assert surviving == list(range(PAGEFUL))

    def test_giving_up_reports_the_violation_rather_than_a_bad_pdf(self, profile) -> None:
        """Beyond the trim limit the result carries violations, so the caller
        fails loudly instead of shipping a two-page CV.

        ``trims == TRIM_LIMIT`` pins that the loop gave up at its bound rather
        than bailing out early: a loop that refused to trim at all would also
        return a non-empty ``violations`` here.
        """
        result = render_to_fit(profile, cv(PAGEFUL + 15))
        assert result.trims == TRIM_LIMIT
        assert [v.kind for v in result.violations] == [ViolationKind.PAGE_COUNT]

    def test_the_returned_render_describes_the_returned_content(self, profile) -> None:
        """A ``FitResult`` must not pair trimmed content with a pre-trim
        render.

        The give-up path is the only place ``rendered`` and ``content`` can
        diverge, and a stale pairing still satisfies ``violations != ()``, so
        nothing else in this file would notice a regression here.
        """
        result = render_to_fit(profile, cv(PAGEFUL + 15))
        assert result.trims > 0 and result.violations != ()  # the give-up path, not a lucky fit

        again = render_pdf(assemble(profile, result.content))
        assert again.page_count == result.rendered.page_count
        assert len(again.boxes) == len(result.rendered.boxes)


CODE_URL = "https://github.com/example/lazy-apply"
APP_URL = "https://lazy-apply.example.app/"
"""Trailing slash: ``HttpUrl`` normalises a bare authority that way, and the
template renders the normalised string. Both sides of the link check go
through ``HttpUrl``, so the normalisation cancels -- but a literal written
without it does not match what the PDF carries."""


def project(**overrides) -> CvContent:
    """A CV whose only content is one project carrying Code and App links.

    Project links come from evidence front matter, never from ``profile.json``
    -- which is precisely why the expected-URL set cannot be built from the
    profile alone.
    """
    entry = CvEntry(
        label="Lazy Apply",
        period="2026 - present",
        detail="",
        links=(Link(label="Code", url=CODE_URL), Link(label="App", url=APP_URL)),
        bullets=(CvBullet(text=SHORT, rank=0),),
        **overrides,
    )
    return CvContent(summary="A summary.", projects=(entry,))


class TestExpectedUrls:
    """``expected_urls`` is asserted directly, not only through the loop.

    An end-to-end "no violation" assertion alone cannot tell a correct
    expected set from a link check that was accidentally disabled: both are
    silent. Exact set equality here fails for a profile-only implementation
    (the bug), for one that forgot ``CvEntry.url``, and for one that cheated
    by echoing back whatever the PDF happened to contain.
    """

    def test_project_links_are_expected_even_though_the_profile_has_none(self) -> None:
        profile = Profile(
            profile_id="dana-levi",
            name="Jane Doe",
            headline="Full-Stack Engineer",
            location="Tel Aviv",
            email="jane@example.com",
            links=(Link(label="GitHub", url="https://github.com/janedoe"),),
        )
        assert expected_urls(profile, project()) == frozenset(
            {"https://github.com/janedoe", CODE_URL, APP_URL}
        )

    def test_an_experience_entry_url_is_expected(self, profile) -> None:
        """``CvEntry.url`` hyperlinks the employer heading. It is copied from
        ``Profile.position.url``, but only ``content`` is what the template
        reads, so dropping it here would flag every CV with a linked employer.
        """
        content = cv(1).model_copy(
            update={
                "experience": (
                    cv(1).experience[0].model_copy(update={"url": "https://northwind.example.com"}),
                )
            }
        )
        assert expected_urls(profile, content) == frozenset({"https://northwind.example.com"})

    def test_a_job_the_page_leaves_out_is_not_expected(self, profile) -> None:
        """Catches expecting every profile position's URL. A job with no
        evidence for this posting is not on the page, so the check failed a
        correct CV the first time a real profile carried employer links."""
        absent = Position(
            company="Orchid Labs",
            title="Software Engineer",
            start="2018-09",
            end="2022-02",
            url="https://orchid.example.com",
        )
        with_job = profile.model_copy(update={"positions": (absent,)})

        assert expected_urls(with_job, cv(1)) == frozenset()


class TestLinkFidelity:
    def test_a_project_carrying_links_is_not_a_spurious_mismatch(self, profile) -> None:
        """The whole-loop version of the above: a CV citing a project renders
        hrefs the profile has never heard of, and that must not read as a
        tampered document.
        """
        result = render_to_fit(profile, project())
        assert result.violations == ()
        assert result.rendered.links == frozenset({CODE_URL, APP_URL})


class TestTheRenderedHtml:
    def test_the_fit_result_carries_the_html_it_rendered(self, profile: Profile) -> None:
        """The CV store keeps the HTML beside the PDF so a stored CV can be
        diffed by hand. Catches a loop that returns the PDF alone, which would
        force `persist` to re-assemble -- and a re-assembled document is not
        necessarily the one that was measured."""
        content = cv(3)

        result = render_to_fit(profile, content)

        assert result.html.startswith("<!DOCTYPE html>") or "<html" in result.html

    def test_the_html_is_the_one_that_survived_trimming(self, profile: Profile) -> None:
        """Catches a loop that captures the html on the first pass and keeps
        it while trimming later rounds -- the stored file would then show
        bullets the PDF does not have, which is the one thing a side-by-side
        pdf/html pair must never do."""
        content = cv(PAGEFUL + 6)

        result = render_to_fit(profile, content)

        assert result.trims > 0, "the fixture must be long enough to force a trim"
        surviving = [bullet.text for bullet in result.content.all_bullets]
        assert all(text in result.html for text in surviving)
        assert result.html == assemble(profile, result.content)
