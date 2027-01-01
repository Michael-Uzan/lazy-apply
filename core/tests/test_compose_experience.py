"""The summary's opening: the words code writes, and the join with the rest."""

from pathlib import Path

import pytest

from lazyapply_core.compose.cache import TitleCache
from lazyapply_core.compose.experience import (
    join_summary,
    opening_for,
    stored_opening,
    summary_opening,
)
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.schema import PickedTitle
from lazyapply_core.domain import Profile, Role, TargetRole
from test_compose_brief import PROFILE, ROLE

OPENING = "Backend Engineer with 8+ years of experience"


class TestOpening:
    def test_the_opening_names_the_title_and_the_years(self) -> None:
        """Catches wording that drifts from the agreed sentence."""
        assert summary_opening("Backend Engineer", 8) == OPENING


class TestJoin:
    def test_a_lowercase_continuation_finishes_the_sentence(self) -> None:
        """Catches a join that always ends the opening with a full stop."""
        assert join_summary(OPENING, "building APIs.") == f"{OPENING} building APIs."

    def test_a_capitalised_continuation_becomes_its_own_sentence(self) -> None:
        """Catches lowercasing the model's first word, which turns React into
        react."""
        assert join_summary(OPENING, "React apps shipped.") == f"{OPENING}. React apps shipped."

    def test_a_repeated_opening_appears_once(self) -> None:
        """Catches a blind concatenation of a model that copied the opening."""
        joined = join_summary(OPENING, f"{OPENING} building APIs.")

        assert joined == f"{OPENING} building APIs."

    def test_a_repeated_tail_of_the_opening_appears_once(self) -> None:
        """Catches "years of experience with 8+ years of experience", which
        the duration check then fails the CV for."""
        joined = join_summary(OPENING, "with 8+ years of experience building APIs.")

        assert joined == f"{OPENING} building APIs."

    def test_a_repeated_title_with_a_reworded_tail_appears_once(self) -> None:
        """Catches a check that only strips an exact copy of the opening or of
        its "with ..." tail. A model that repeats the title and rewords the
        rest ("with experience building") matches neither, and the title
        prints twice."""
        joined = join_summary(OPENING, "Backend Engineer with experience building APIs.")

        assert joined == f"{OPENING} building APIs."

    def test_a_repeated_title_alone_appears_once(self) -> None:
        """Catches stripping the title only when "with" follows it, which
        leaves "Backend Engineer building APIs" after the opening."""
        joined = join_summary(OPENING, "Backend Engineer building APIs.")

        assert joined == f"{OPENING} building APIs."

    def test_a_word_that_merely_starts_like_the_title_is_kept(self) -> None:
        """Catches a bare prefix match, which would cut "Backend Engineering
        teams" down to "ing teams"."""
        joined = join_summary(OPENING, "Backend Engineering teams led.")

        assert joined == f"{OPENING}. Backend Engineering teams led."

    def test_leading_punctuation_is_dropped(self) -> None:
        """Catches ". ," on the page."""
        assert join_summary(OPENING, ", building APIs.") == f"{OPENING} building APIs."

    def test_an_empty_continuation_still_ends_the_sentence(self) -> None:
        """Catches an IndexError on the first character of nothing."""
        assert join_summary(OPENING, "  ") == f"{OPENING}."

    def test_no_opening_leaves_the_summary_alone(self) -> None:
        """Catches a stray full stop in front of an ordinary summary."""
        assert join_summary("", "Backend work.") == "Backend work."


FULL_STACK = "Full-Stack & AI Engineer"
ENTRIES = ((FULL_STACK, 8), ("QA Engineer", 1))


class Picks(FakeComposer):
    """Answers the same entry number every time."""

    def __init__(self, entry: int | None) -> None:
        super().__init__()
        self._entry = entry

    def pick_title(self, role: Role, titles: tuple[str, ...]) -> PickedTitle:
        self.picks += 1
        return PickedTitle(entry=self._entry)


def looking_for(*entries: tuple[str, int]) -> Profile:
    targets = tuple(TargetRole(title=title, years=years) for title, years in entries)

    return PROFILE.model_copy(update={"looking_for": targets})


class TestOpeningFor:
    def test_the_picked_entry_is_copied(self) -> None:
        """Catches a title or number taken from anywhere but the entry."""
        opening = opening_for(ROLE, looking_for(*ENTRIES), composer=Picks(1))

        assert opening == f"{FULL_STACK} with 8+ years of experience"

    def test_three_years_is_enough(self) -> None:
        """Catches a strict "more than three"."""
        opening = opening_for(ROLE, looking_for((FULL_STACK, 3)), composer=Picks(1))

        assert opening == f"{FULL_STACK} with 3+ years of experience"

    def test_a_short_entry_gets_nothing(self) -> None:
        """Catches falling back to a longer entry from another field."""
        assert opening_for(ROLE, looking_for(*ENTRIES), composer=Picks(2)) == ""

    def test_no_pick_means_no_opening(self) -> None:
        """Catches defaulting to the first entry."""
        assert opening_for(ROLE, looking_for(*ENTRIES), composer=Picks(None)) == ""

    def test_a_number_outside_the_list_means_no_opening(self) -> None:
        """Catches zero indexing the last entry, and an IndexError past it."""
        for entry in (0, 3):
            assert opening_for(ROLE, looking_for(*ENTRIES), composer=Picks(entry)) == ""

    def test_no_list_makes_no_call(self) -> None:
        """Catches paying a model to choose from nothing."""
        composer = Picks(1)

        assert opening_for(ROLE, looking_for(), composer=composer) == ""
        assert composer.picks == 0

    def test_no_entry_long_enough_makes_no_call(self) -> None:
        """Catches paying for an answer that cannot be used."""
        composer = Picks(1)

        assert opening_for(ROLE, looking_for(("QA Engineer", 1)), composer=composer) == ""
        assert composer.picks == 0


class TestPickCache:
    def test_one_posting_is_asked_once(self, tmp_path: Path) -> None:
        """Catches a pick that can change between two runs of one posting."""
        composer, cache = Picks(1), TitleCache(tmp_path)

        first = opening_for(ROLE, looking_for(*ENTRIES), composer=composer, cache=cache)
        second = opening_for(ROLE, looking_for(*ENTRIES), composer=composer, cache=cache)

        assert first == second
        assert composer.picks == 1

    def test_an_edited_number_needs_no_new_pick(self, tmp_path: Path) -> None:
        """Catches caching the finished sentence, which serves the old number."""
        composer, cache = Picks(1), TitleCache(tmp_path)
        opening_for(ROLE, looking_for(*ENTRIES), composer=composer, cache=cache)

        edited = looking_for((FULL_STACK, 9), ("QA Engineer", 1))
        opening = opening_for(ROLE, edited, composer=composer, cache=cache)

        assert "9+" in opening
        assert composer.picks == 1

    def test_an_edited_title_is_picked_again(self, tmp_path: Path) -> None:
        """Catches a key without the titles, which keeps a number that now
        points at a different entry."""
        composer, cache = Picks(1), TitleCache(tmp_path)
        opening_for(ROLE, looking_for(*ENTRIES), composer=composer, cache=cache)

        edited = looking_for(("Backend Engineer", 8), ("QA Engineer", 1))
        opening_for(ROLE, edited, composer=composer, cache=cache)

        assert composer.picks == 2


class TestFakePick:
    def test_the_fake_picks_the_title_sharing_words_with_the_posting(self) -> None:
        """Catches an offline run that never shows an opening."""
        titles = ("QA Analyst", FULL_STACK)

        assert FakeComposer().pick_title(ROLE, titles).entry == 2

    def test_the_fake_picks_none_when_nothing_is_shared(self) -> None:
        """Catches an offline run that claims years for any posting."""
        assert FakeComposer().pick_title(ROLE, ("Pastry Chef",)).entry is None

    def test_the_years_are_never_sent_with_the_titles(self) -> None:
        """Catches a pick swayed by whichever entry claims the most years."""

        class Records(Picks):
            sent: tuple[str, ...] = ()

            def pick_title(self, role: Role, titles: tuple[str, ...]) -> PickedTitle:
                self.sent = titles
                return super().pick_title(role, titles)

        composer = Records(1)
        opening_for(ROLE, looking_for(*ENTRIES), composer=composer)

        assert composer.sent == (FULL_STACK, "QA Engineer")


@pytest.mark.parametrize("title", ["Full-Stack & AI Engineer", "Node.js Engineer (Lead)"])
@pytest.mark.parametrize("rest", ["building React apps.", "Rebuilt a dashboard with 3 teams.", ""])
def test_the_opening_is_read_back_from_the_summary_it_was_joined_to(title: str, rest: str) -> None:
    """Catches a change to the words of the opening that leaves the reader of stored CVs behind,
    and a title with a dot in it cut short."""
    opening = summary_opening(title, 8)

    assert stored_opening(join_summary(opening, rest)) == opening


def test_a_summary_with_no_opening_has_none() -> None:
    """Catches years in the middle of the prose taken for the opening, which would lock every
    word before them."""
    assert stored_opening("Engineer who builds React apps. Worked with 3 teams.") == ""
