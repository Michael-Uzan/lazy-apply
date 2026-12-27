"""The phrases a summary may be asked to drop: code's list, never the user's."""

from typing import Any

from lazyapply_core.compose.revise.phrases import omit_phrases


def _phrases(
    fixtures: dict[str, Any], summary: str, *, opening: str = "", stack: tuple[str, ...] = ()
) -> Any:
    profile = fixtures["profile"].model_copy(update={"stack": stack})
    content = fixtures["content"].model_copy(update={"summary": summary})

    return omit_phrases(content, evidence=fixtures["by_id"], profile=profile, opening=opening)


def test_a_multi_word_entry_is_one_phrase(content_fixtures: dict[str, Any]) -> None:
    """Catches splitting on spaces: 'Google Cloud Platform' is one thing a
    user wants gone, and 'Cloud' alone would take out the wrong words."""
    found = _phrases(
        content_fixtures,
        "Engineer on Google Cloud Platform.",
        stack=("Google Cloud Platform", "Kubernetes"),
    )

    assert found == ("Google Cloud Platform",)


def test_a_tag_on_any_block_counts(content_fixtures: dict[str, Any]) -> None:
    """Catches reading the profile stack only: the summary draws on evidence
    tags too, and graphql is a tag on a Northwind block."""
    assert "graphql" in _phrases(content_fixtures, "Engineer who ships graphql services.")


def test_a_phrase_only_in_the_opening_is_not_offered(content_fixtures: dict[str, Any]) -> None:
    """Catches offering the code-written opening: it is a declared fact, never
    the model's to rewrite, so removing it would silently do nothing."""
    found = _phrases(
        content_fixtures,
        "Kubernetes engineer. Builds services.",
        opening="Kubernetes engineer.",
        stack=("Kubernetes",),
    )

    assert found == ()


def test_matching_ignores_case_and_accents(content_fixtures: dict[str, Any]) -> None:
    """Catches an exact-case match: the summary may say 'pokédex' for a tag
    'Pokedex', and the user sees one name."""
    found = _phrases(content_fixtures, "Built a pokédex.", stack=("Pokedex",))

    assert found == ("Pokedex",)


def test_a_substring_of_another_word_is_not_a_phrase(content_fixtures: dict[str, Any]) -> None:
    """Catches a substring match: 'Go' is not in 'Django'."""
    assert _phrases(content_fixtures, "Wrote Django services.", stack=("Go",)) == ()


def test_the_list_is_sorted_and_has_no_repeats(content_fixtures: dict[str, Any]) -> None:
    """Catches an order that follows set iteration, which would reshuffle the
    picker between runs."""
    found = _phrases(
        content_fixtures, "Python and Docker and python.", stack=("Python", "Docker", "python")
    )

    assert found == tuple(sorted(set(found), key=str.casefold))
    assert len(found) == 2
