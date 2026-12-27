"""The two composers' revise calls: the offline one's behaviour, the real one's request.

The fake is held to the property every fake here is: it quotes only what it
was given, so a verifier failure in an offline run means the verifier is wrong.
The Claude composer is checked for request shape only, with an injected client.
"""

import pytest

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.claude import ClaudeComposer
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.revise_prompts import REVISE_SUMMARY_SYSTEM, bullet_system
from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary
from lazyapply_core.domain import Move
from test_claude_composer import FakeClient, composer
from test_compose_fake import PROFILE, evidence, role_for

BLOCK = evidence(
    "dashboard",
    "Rebuilt the dashboard in React. Introduced virtualized rendering with GraphQL. "
    "Owned the rollout end to end.",
)
ROLE = role_for("react_production")


def revise(
    move: Move, text: str = "One sentence. Two sentences.", term: str | None = None
) -> ComposedBullet:
    return FakeComposer().revise_bullet(
        move,
        text=text,
        requirement_id="react_production",
        budget="bullet",
        cited=(BLOCK,),
        term=term,
        role=ROLE,
    )


class TestFakeBullets:
    def test_shorter_is_shorter(self) -> None:
        """Catches a fake SHORTER that returns its input, which would let every
        offline test of 'the page got shorter' pass on nothing."""
        assert len(revise(Move.SHORTER).text) < len("One sentence. Two sentences.")
        assert len(revise(Move.SHORTER, "Just one sentence here.").text) < len(
            "Just one sentence here."
        )

    def test_emphasize_starts_from_the_sentence_naming_the_term(self) -> None:
        """Catches an EMPHASIZE that ignores its term: the line would be the
        same as for REGENERATE and no test could tell the button worked."""
        assert revise(Move.EMPHASIZE, term="GraphQL").text.startswith("Introduced virtualized")

    def test_every_move_writes_only_words_from_the_cited_block(self) -> None:
        """Catches a fake that invents text. The point of the fake is that a
        verifier failure offline means the verifier is wrong."""
        block_words = set(BLOCK.body.lower().replace(".", "").split())

        for move in (Move.EMPHASIZE, Move.REGENERATE, Move.DIFFERENT_EXAMPLE):
            written = revise(move, term="react" if move is Move.EMPHASIZE else None)
            assert set(written.text.lower().replace(".", "").split()) <= block_words

    def test_the_answer_cites_what_it_was_shown_and_keeps_the_requirement(self) -> None:
        """Catches an answer that cites nothing or answers a different
        requirement, either of which every later check would trip over."""
        written = revise(Move.REGENERATE)

        assert written.evidence_ids == [BLOCK.evidence_id]
        assert written.requirement_id == "react_production"

    def test_the_same_inputs_give_the_same_line_and_calls_are_counted(self) -> None:
        """Catches nondeterminism, which would make a cache-hit test unable to
        tell a hit from luck, and a missing counter, which those tests read."""
        fake = FakeComposer()
        args = {
            "text": "x",
            "requirement_id": "react_production",
            "budget": "bullet",
            "cited": (BLOCK,),
            "term": None,
            "role": ROLE,
        }

        assert fake.revise_bullet(Move.REGENERATE, **args) == fake.revise_bullet(
            Move.REGENERATE, **args
        )
        assert fake.revisions == 2


class TestFakeSummary:
    def test_shorter_is_shorter_and_regenerate_differs(self) -> None:
        """Catches a summary revision that returns its input."""
        fake = FakeComposer()
        text = "First sentence. Second sentence."

        shorter = fake.revise_summary(
            Move.SHORTER, text=text, bullets=(), term=None, role=ROLE, profile=PROFILE
        )
        again = fake.revise_summary(
            Move.REGENERATE, text=text, bullets=(), term=None, role=ROLE, profile=PROFILE
        )

        assert shorter.text == "First sentence."
        assert again.text != text

    def test_omit_removes_the_phrase_and_nothing_else(self) -> None:
        """Catches an OMIT that falls through to the regenerate answer, which
        rewrites the whole summary and would still 'succeed'."""
        text = "Engineer on Google Cloud Platform. Ships services."

        omitted = FakeComposer().revise_summary(
            Move.OMIT,
            text=text,
            bullets=(),
            term="Google Cloud Platform",
            role=ROLE,
            profile=PROFILE,
        )

        assert omitted.text == "Engineer on. Ships services."


class TestClaudeRevise:
    def bullet(self) -> ComposedBullet:
        return ComposedBullet(
            requirement_id="react_production", evidence_ids=["ev_test__dashboard"], text="Did it."
        )

    def test_the_system_prompt_is_the_moves_and_the_schema_is_a_bullet(self) -> None:
        """Catches one prompt for every move, which would make the button
        mean nothing, and free text back, which would lose the citation."""
        client = FakeClient(self.bullet())

        composer(client).revise_bullet(
            Move.SHORTER,
            text="Long.",
            requirement_id="react_production",
            budget="bullet",
            cited=(BLOCK,),
            term=None,
            role=ROLE,
        )

        call = client.messages.calls[0]
        assert call["system"] == bullet_system(Move.SHORTER, "bullet")
        assert call["output_format"] is ComposedBullet

    def test_the_prompt_carries_the_line_and_the_block(self) -> None:
        """Catches a call that sends instructions and forgets the data."""
        client = FakeClient(self.bullet())

        composer(client).revise_bullet(
            Move.REGENERATE,
            text="Long line.",
            requirement_id="react_production",
            budget="bullet",
            cited=(BLOCK,),
            term=None,
            role=ROLE,
        )

        prompt = client.messages.calls[0]["messages"][0]["content"]
        assert "Long line." in prompt
        assert "[ev_test__dashboard]" in prompt

    def test_the_summary_call_uses_the_summary_prompt(self) -> None:
        """Catches the summary revised under a bullet's rules, which cap it at
        a bullet's length."""
        client = FakeClient(ComposedSummary(text="Short."))

        composer(client).revise_summary(
            Move.SHORTER, text="Long summary.", bullets=(), term=None, role=ROLE, profile=PROFILE
        )

        call = client.messages.calls[0]
        assert call["system"] == REVISE_SUMMARY_SYSTEM[Move.SHORTER]
        assert call["output_format"] is ComposedSummary

    def test_omit_sends_the_omit_prompt_and_the_phrase(self) -> None:
        """Catches OMIT sent under another move's prompt, or with the phrase
        left out of the brief: the model would be asked to shorten, or to
        remove nothing."""
        client = FakeClient(ComposedSummary(text="Short."))

        composer(client).revise_summary(
            Move.OMIT,
            text="Long summary.",
            bullets=(),
            term="Kubernetes",
            role=ROLE,
            profile=PROFILE,
        )

        call = client.messages.calls[0]
        assert call["system"] == REVISE_SUMMARY_SYSTEM[Move.OMIT]
        assert "<emphasis>\nKubernetes\n</emphasis>" in call["messages"][0]["content"]

    def test_drop_has_no_prompt_and_makes_no_call(self) -> None:
        """Catches DROP reaching a model. It asks nothing of one, and a call
        spent on it is money for a deletion."""
        client = FakeClient(self.bullet())

        with pytest.raises(CompositionError, match="drop"):
            ClaudeComposer(client=client).revise_bullet(
                Move.DROP,
                text="x",
                requirement_id="r",
                budget="bullet",
                cited=(BLOCK,),
                term=None,
                role=ROLE,
            )

        assert client.messages.calls == []
