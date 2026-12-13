from lazyapply_core.compose.base import ProjectDigest
from lazyapply_core.compose.brief import render_ranking
from test_compose_brief import ROLE


def test_brief_carries_block_titles_and_tags_but_no_prose() -> None:
    """Catches sending whole evidence bodies for every project: the ranking
    needs what each project is about, and the prose is both the cost and the
    private part."""
    digest = ProjectDigest(
        position_id="hlid", name="Hlid", blocks=("Grounded agent loop [llm, agents]",)
    )

    brief = render_ranking(ROLE, (digest,))

    assert 'id="hlid"' in brief
    assert "Grounded agent loop [llm, agents]" in brief
    assert ROLE.requirements[0].text in brief
