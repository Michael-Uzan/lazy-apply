"""The check a polished draft has to pass before it can become evidence."""

from __future__ import annotations

import time

import pytest

from evidence_fixtures import ANSWERS, DRAFT, TITLE
from lazyapply_core.polish.check import Failure, check_draft
from lazyapply_core.polish.request import PolishRequest
from lazyapply_core.stories.templates import template_by_slug


def _request(job_title: str | None = None, **answers: str) -> PolishRequest:
    template = template_by_slug("high-impact-work")
    assert template is not None

    return PolishRequest(
        template=template, title=TITLE, answers={**ANSWERS, **answers}, job_title=job_title
    )


@pytest.mark.parametrize(
    ("draft", "kind", "text"),
    [
        ("Cut design time by 50%.", "number", "50"),
        ("Four teams adopted it.", "number", "four"),
        ("Shipped the library in 2024.", "number", "2024"),
        ("Built the library with Kubernetes.", "tool", "kubernetes"),
        ("Built it for enterprise users.", "scope", "enterprise"),
        ("I managed the team.", "level", "managed"),
        ("Ran it over two years.", "number", "two years"),
        ("Spent 2+ years on it.", "number", "2+ years"),
        ("Made builds 3x faster.", "number", "3"),
        ("It now serves 6k users.", "tool", "6k"),
        ("Replaced 30+ variants.", "tool", "30+"),
    ],
)
def test_an_invention_fails(draft: str, kind: str, text: str) -> None:
    """Catches a rule left out of the check: the claim would reach a CV with a citation.
    Also catches one phrase reported twice, as a span and again as a number or a tool."""
    assert check_draft(draft, _request()) == (Failure(kind=kind, text=text),)


@pytest.mark.parametrize(
    "draft",
    [
        "I led the rebuild and turned 30 variants into six.",
        "The audit led to one shared set of components.",
        "Built shared components in React and Storybook.",
        DRAFT,
        "I led it: Storybook's stories cover the shared React components.",
        "Every team built its own buttons, so I'm the one who listed them, e.g. in Storybook.",
        "I\u2019ve replaced 30 variants with 6, and I\u2019d built them in React.",
    ],
)
def test_a_faithful_draft_passes(draft: str) -> None:
    """Catches a check that compares spelling or capitals, reads "led to" as leading, or reads
    an apostrophe or "e.g." as a tool: it would reject correct drafts and get switched off."""
    assert check_draft(draft, _request()) == ()


@pytest.mark.parametrize(
    ("said", "draft"),
    [
        ("the Pokédex screen", "Rebuilt the Pokedex screen."),
        ("the Pokedex screen", "Rebuilt the Pokédex screen."),
        ("1,200 users", "It now serves 1,200 users."),
        ("1200 users", "It now serves 1,200 users."),
        ("1,200 users", "It now serves 1200 users."),
        ("30% faster", "Made it 30% faster."),
        ("in prod since 2023", "Running in Production since 2023."),
    ],
)
def test_accents_separators_and_percentages_pass(said: str, draft: str) -> None:
    """Catches comparing raw characters: the owner's own fact, typed another way, would fail."""
    assert check_draft(draft, _request(result=said)) == ()


def test_a_senior_job_title_supports_senior_and_nothing_else() -> None:
    """Catches the job title joining the sources: a tool or number in a title would count
    as something said about this story."""
    request = _request(job_title="Senior Kubernetes Engineer, Team 9")

    assert check_draft("Worked on it as a Senior on 9 Kubernetes clusters.", request) == (
        Failure(kind="number", text="9"),
        Failure(kind="tool", text="kubernetes"),
    )


def test_a_head_of_job_title_is_not_read_as_a_tool() -> None:
    """Catches "Head" passing the level check and then failing as an unknown technology."""
    request = _request(job_title="Head of Design")

    assert check_draft("I did this as Head of the group.", request) == ()


def test_a_repeated_invention_is_reported_once() -> None:
    """Catches one failure per occurrence: the screen would list the same word twice."""
    failures = check_draft("Saved 50% and then 50% more.", _request())

    assert failures == (Failure(kind="number", text="50"),)


@pytest.mark.parametrize(
    ("said", "draft"),
    [
        ("", "Rebuilt the Design System in React."),
        ("", "The components are React-based and Storybook-documented."),
        ("wrote apis", "Designed the API for it."),
        ("12 screens", "Then Twelve screens moved over."),
    ],
)
def test_the_owners_names_in_another_shape_pass(said: str, draft: str) -> None:
    """Catches comparing whole hyphenated or plural tokens, or reading a capital number word
    as a tool: the owner's own words would fail."""
    assert check_draft(draft, _request(result=said)) == ()


def test_an_invented_name_before_a_hyphen_still_fails() -> None:
    """Catches the hyphen rule hiding the name it splits off."""
    failures = check_draft("It is a Kubernetes-based rollout.", _request())

    assert failures == (Failure(kind="tool", text="kubernetes"),)


def test_a_short_word_ending_in_s_is_not_read_as_a_plural() -> None:
    """Catches "AWS" in the notes also allowing an invented "AW"."""
    failures = check_draft("Moved it to AW hosting.", _request(result="aws"))

    assert failures == (Failure(kind="tool", text="aw"),)


def test_the_sources_are_the_title_and_every_answer() -> None:
    """Catches a source set that drops the title, failing drafts that only name the story."""
    assert _request().sources() == (TITLE, *ANSWERS.values())


def _said(said: str) -> PolishRequest:
    """A story with one answer, so that nothing else can support a draft."""
    template = template_by_slug("high-impact-work")
    assert template is not None

    return PolishRequest(
        template=template, title="Checkout rebuild", answers={"result": said}, job_title=None
    )


@pytest.mark.parametrize(
    ("said", "draft", "kind", "text"),
    [
        ("12 people", "It took twelve years.", "number", "twelve years"),
        ("20 screens", "It took twenty months.", "number", "twenty months"),
        ("dozens of screens", "It took a dozen years.", "number", "dozen years"),
        ("I managed to finish it in time", "I managed the team.", "level", "managed"),
        ("x", "I own the build.", "level", "owned"),
        ("x", "We own the build.", "level", "owned"),
        ("x", "Headed the rollout.", "level", "led"),
        ("headed to production", "Headed the rollout in production.", "level", "led"),
        ("s3 api", "Used Kafka's API.", "tool", "kafka"),
        ("built tools", "Built large\u2011scale tools.", "scope", "at scale"),
        ("built tools", "Built large\u2010scale tools.", "scope", "at scale"),
        ("built tools", "Built tools for use at\nscale.", "scope", "at scale"),
        ("two people", "Took two\u2011years.", "number", "two-years"),
        ("20 teams, five people", "Twenty five teams moved.", "number", "twenty five"),
        ("25 screens", "Moved thirteen screens.", "number", "thirteen"),
        ("30 variants became 6", "Cut the variants by 30%.", "number", "30%"),
        ("30 variants became 6", "Cut the variants by 30 percent.", "number", "30 percent"),
        ("30 variants became 6", "Cut them by thirty per cent.", "number", "thirty per cent"),
        ("x", "Spearheaded the rebuild.", "level", "led"),
        ("x", "Oversaw the rebuild.", "level", "supervised"),
        ("x", "Overseeing the rebuild.", "level", "supervised"),
        ("x", "Tripling the throughput.", "number", "tripling"),
        ("x", "Halving the build.", "number", "halving"),
        ("x", "Served a hundred stores.", "number", "hundred"),
        ("x", "Served a thousand stores.", "number", "thousand"),
        ("200 ms", "Cut it to 200s.", "number", "200s"),
        ("200 s", "Cut it to 200ms.", "number", "200ms"),
        ("16 GB", "Moved to 16TB boxes.", "number", "16tb"),
        ("1.5 hours", "Took 1.5 years.", "number", "1.5 years"),
    ],
)
def test_a_reviewed_invention_fails(said: str, draft: str, kind: str, text: str) -> None:
    """Catches the gaps a review found: each draft here once passed, or was named wrongly."""
    assert check_draft(draft, _said(said)) == (Failure(kind=kind, text=text),)


@pytest.mark.parametrize(
    ("said", "draft"),
    [
        ("twelve months", "Took 12 months."),
        ("twenty months", "Took 20 months."),
        ("one month", "Took 1 month."),
        ("5 components became one", "Turned 5 components into 1."),
        ("a dozen years", "It took a dozen years."),
        ("12 years", "It took twelve years."),
        ("cut the build time", "I managed to cut the build time."),
        ("I own the build", "Owned the build."),
        ("every team had its own buttons", "Every team had its own buttons."),
        ("headed the rollout", "Headed the rollout."),
        ("x", "It was headed to the bin."),
        ("s3 api", "Used S3's API."),
        ("moved to ec2", "Moved to EC2\u2019s hosts."),
        ("c++ build", "Kept C++'s build."),
        ("built large-scale tools", "Built large\u2011scale tools."),
        ("react", "Used React\u2011based pages."),
        ("25 screens", "Moved twenty-five screens."),
        ("32 screens", "Moved thirty-two screens."),
        ("twenty five teams", "25 teams moved."),
        ("31 screens", "We moved Thirty-One screens."),
        ("15 screens", "Moved fifteen screens."),
        ("30%", "Made it 30 percent faster."),
        ("30 percent", "Made it 30% faster."),
        ("thirty per cent", "Made it 30% faster."),
        ("30%", "It gained 30."),
        ("I spearheaded it", "Led it."),
        ("I led it", "Spearheaded it."),
        ("I supervised it", "Oversaw it."),
        ("a directed graph", "Drew a directed graph."),
        ("tripled it", "Tripling it paid off."),
        ("halved it", "Halving it paid off."),
        ("hundreds of stores", "Served a hundred stores."),
        ("a thousand stores", "Served thousands of stores."),
        ("x", "I double-checked it."),
        ("200 ms", "Cut it to 200ms."),
        ("200ms", "Cut it to 200 ms."),
        ("16 GB", "Moved to 16GB boxes."),
        ("16GB", "Moved to 16 GB boxes."),
        ("16 GB", "Counted every GB."),
        ("1.5 years", "Took 1.5 years."),
    ],
)
def test_a_reviewed_faithful_draft_passes(said: str, draft: str) -> None:
    """Catches the false alarms a review found, and the fix for an invention overreaching."""
    assert check_draft(draft, _said(said)) == ()


@pytest.mark.parametrize(
    "draft",
    [
        "It took s\u0131x months.",
        "It took two year\u017f.",
        "F\u0131fty teams, twenty-s\u0131x screens, 30 \u017f.",
        "\u0662\u0663% and \uff15 years.",
        "",
    ],
)
def test_no_text_makes_the_check_raise(draft: str) -> None:
    """Catches an assert or a lookup on a letter that only matches by case folding."""
    check_draft(draft, _said(draft))
    check_draft(draft, _said("x"))


def test_a_reported_number_is_not_repeated_as_a_measure() -> None:
    """Catches the exact matching of units naming an unsaid figure a second time."""
    assert check_draft("Cut it to 90ms.", _said("200 ms")) == (Failure(kind="number", text="90"),)


@pytest.mark.parametrize(
    ("said", "draft"),
    [
        ("5-10 ms", "From 5 to 10 ms."),
        ("200-ms budget", "A 200 ms budget."),
        ("300 to 200 ms", "From 300 ms to 200 ms."),
        ("between 5 and 10 ms", "Held it at 5ms."),
        ("200 milliseconds", "Cut it to 200 ms."),
        ("5 minutes", "Now 5 min."),
        ("3 hours", "Now 3 hrs."),
        ("20 seconds", "Now 20 secs."),
        ("16 gigabytes", "Moved to 16GB boxes."),
        ("16GB", "Counted every GB."),
        ("five minutes", "Now 5 min."),
        ("30-50%", "Cut it 30% to 50%."),
        ("30 to 50 percent", "Between 30% and 50%."),
        ("30-40%", "Cut it by 30%."),
        ("30 pct", "Cut it by 30%."),
        ("30\uff05", "Cut it by 30 percent."),
        ("30%", "Cut it by 30 pct."),
        ("20 one-off scripts", "Wrote twenty one-off scripts."),
        ("25 screens", "Moved twenty five screens."),
        ("2 tiers", "Kept two second-tier vendors."),
        ("the 1990s", "Code from the 1990s."),
    ],
)
def test_a_measure_said_another_way_passes(said: str, draft: str) -> None:
    """Catches units and percentages compared as written: ranges, long names and hyphens are
    the owner's own figure in another shape."""
    assert check_draft(draft, _said(said)) == ()


@pytest.mark.parametrize(
    ("said", "draft", "text"),
    [
        ("200 ms", "Now 200 s.", "200 s"),
        ("200 users", "Now 200 ms.", "200 ms"),
        ("5 and 10 users", "From 5 to 10 ms.", "5 to 10 ms"),
        ("5 minutes", "Now 5 hrs.", "5 hrs"),
        ("30 variants, 50% faster", "Cut it by 30%.", "30%"),
        ("30 variants", "Cut it by 30 pct.", "30 pct"),
        ("30 variants", "Cut it by 30\uff05.", "30\uff05"),
        ("30 variants", "It was 30%-faster.", "30%"),
        ("hundreds of users", "Made it a hundred percent reliable.", "hundred percent"),
        ("x", "Gained one percent.", "one percent"),
    ],
)
def test_a_figure_given_another_unit_fails(said: str, draft: str, text: str) -> None:
    """Catches a count becoming a duration, a size or a percentage, and a failure named in a
    form the owner cannot find in the draft."""
    assert check_draft(draft, _said(said)) == (Failure(kind="number", text=text),)


@pytest.mark.parametrize("unit", ["1", "1.", "1,", "1-", "1 ", "1 to ", "one-", "- ", "5 ms "])
def test_a_long_run_is_checked_quickly(unit: str) -> None:
    """Catches a pattern that restarts inside a number: it takes minutes on a pasted blob."""
    text = (unit * 50_000)[:50_000]
    started = time.perf_counter()

    check_draft(f"{text}x", _said(text))

    assert time.perf_counter() - started < 2


@pytest.mark.parametrize(
    ("said", "draft", "text"),
    [
        ("went from 30 to 6 - 80% less", "Cut it by 6%.", "6%"),
        ("went from 30 to 6 \u2013 80% less", "Cut it by 6%.", "6%"),
        ("merged 6 - 200 ms faster", "Took 6 ms.", "6 ms"),
        ("merged 6 and 30% of docs", "Cut it by 6%.", "6%"),
        ("5 or 10 ms", "Took 5 ms.", "5 ms"),
        ("built it", "Took one hour.", "one hour"),
        ("built it", "Took one year.", "one year"),
        ("x", "Took 1 ms.", "1"),
        ("200+ users", "Took 200+ ms.", "200+ ms"),
        ("200 ms", "Took 200+ ms.", "200+ ms"),
        ("30 users", "A 30-second-long clip.", "30-second"),
        ("30 users", "A 30 second-long clip.", "30 second"),
    ],
)
def test_a_unit_does_not_reach_an_unrelated_number(said: str, draft: str, text: str) -> None:
    """Catches a dash or an "and" read as a range, which gives a unit to a number that never
    had one; and a "+" or a hyphen hiding a claim. Each is reported once."""
    assert check_draft(draft, _said(said)) == (Failure(kind="number", text=text),)


@pytest.mark.parametrize(
    ("said", "draft"),
    [
        ("from 30 to 6, 80% fewer", "Went from 30 to 6 \u2013 80% fewer."),
        ("from 30 to 6, 80% fewer", "Went from 30 to 6 - 80% fewer."),
        ("shipped in 2023, 30% faster", "Shipped in 2023 \u2013 30% faster."),
        ("merged 6, and 30% of docs", "Merged all 6 and 30% of the docs."),
        ("from a day to an hour", "It fell to one hour."),
        ("under a second", "Loads in under one second."),
        ("a minute", "It took one minute."),
        ("a minute", "It took 1 minute."),
        ("a year", "It took one year."),
        ("200+ ms", "Took 200+ ms."),
        ("two vendors", "Kept two second-tier vendors."),
        ("30-second clip", "A 30-second-long clip."),
    ],
)
def test_a_figure_beside_an_unrelated_unit_passes(said: str, draft: str) -> None:
    """Catches the owner's "80% fewer" refused because a dash lent "%" to the number before
    it, and "a minute" in the notes not counting as one."""
    assert check_draft(draft, _said(said)) == ()


@pytest.mark.parametrize("notes", ["took half an hour", "took half-an hour"])
def test_half_an_hour_is_not_one_hour(notes: str) -> None:
    """Catches the "an" of "half an hour" read as 1, which doubles the owner's figure."""
    assert check_draft("It took one hour.", _request(result=notes)) != ()
    assert check_draft("It took 1 hour.", _request(result=notes)) != ()
