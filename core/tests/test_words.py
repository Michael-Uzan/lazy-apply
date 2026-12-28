"""The ``your words`` block: a story's raw answers, kept where search never reads."""

import pytest

from lazyapply_core.ingest.words import Words, answers_hash, encode, find, written_hash


class TestRoundTrip:
    def test_encode_then_find_returns_the_same_fields(self) -> None:
        """Catches a writer and reader that disagree on continuation lines: a two-line
        answer would come back as one line plus a stray field."""
        words = Words(
            "high-impact-work", {"problem": "slow\n\nand broken", "role": "led it"}, "ab12"
        )
        found, rest = find(f"intro\n\n{encode(words)}\n")
        assert found == words and rest.strip() == "intro"

    def test_an_arrow_in_an_answer_cannot_close_the_comment(self) -> None:
        """Catches a raw `-->` in an answer ending the comment early, which would put
        the rest of the user's notes into the embedded prose."""
        assert "-->" not in encode(Words("t", {"result": "a --> b"}, "x"))[:-3]

    def test_an_arrow_survives_the_round_trip(self) -> None:
        """Catches an encoder that escapes `-->` but a reader that never undoes it:
        the user's text would come back changed."""
        words = Words("t", {"result": "a --> b"}, "x")
        assert find(encode(words))[0] == words

    def test_an_empty_answer_has_no_trailing_space_and_comes_back_empty(self) -> None:
        """Catches `key: ` with a trailing space, which editors strip, and a reader
        that then loses or invents the field."""
        words = Words("t", {"problem": "", "role": "x"}, "w")
        encoded = encode(words)
        assert "\nproblem:\n" in encoded
        assert find(encoded)[0] == words

    def test_field_order_is_kept(self) -> None:
        """Catches a writer that sorts fields: the file would reshuffle the user's
        answers on every save."""
        words = Words("t", {"role": "a", "problem": "b"}, "w")
        found = find(encode(words))[0]
        assert found is not None and list(found.fields) == ["role", "problem"]

    def test_a_multiword_key_round_trips(self) -> None:
        """Catches a key pattern that stops at the first space: template fields
        such as 'what it does' would be cut."""
        words = Words("t", {"what & why": "x", "how-to": "y"}, "w")
        assert find(encode(words))[0] == words


class TestEncodeIsStrict:
    def test_a_key_the_reader_cannot_find_is_refused(self) -> None:
        """Catches a writer that emits `Problem:` or `a:b`: the reader would fold
        that line into the field above and the answer would be silently merged."""
        with pytest.raises(ValueError, match="key"):
            encode(Words("t", {"Problem": "x"}, "w"))

    def test_a_reserved_key_is_refused(self) -> None:
        """Catches a field named `written`: it would overwrite the paragraph hash
        on the next read."""
        with pytest.raises(ValueError, match="reserved"):
            encode(Words("t", {"written": "x"}, "w"))


class TestReading:
    def test_an_unindented_line_joins_the_field_above(self) -> None:
        """Catches a reader that drops a line it cannot place: a hand edit that lost
        two spaces would silently delete part of the user's answer."""
        raw = "<!-- your words\ntemplate: t\nproblem: one\ntwo\nwritten: x\n-->"
        found = find(raw)[0]
        assert found is not None and found.fields["problem"] == "one\ntwo"

    def test_unknown_keys_are_kept_as_fields(self) -> None:
        """Catches a reader that only knows today's template: a field from a newer
        template would vanish on the next save."""
        raw = "<!-- your words\ntemplate: t\nfuture thing: kept\nwritten: x\n-->"
        found = find(raw)[0]
        assert found is not None and found.fields == {"future thing": "kept"}

    def test_a_missing_template_and_written_decode_as_empty(self) -> None:
        """Catches raising on a hand-edited block: being lenient is the point, since
        a raise would lose every other field."""
        found = find("<!-- your words\nproblem: x\n-->")[0]
        assert found == Words("", {"problem": "x"}, "")

    def test_no_block_returns_none_and_the_text_unchanged(self) -> None:
        """Catches a find that strips or rewrites text when there is nothing to find."""
        raw = "just prose\n\n<!-- another comment -->\n"
        assert find(raw) == (None, raw)

    def test_only_the_first_block_counts(self) -> None:
        """Catches a greedy match to the last `-->`, which would swallow prose
        written between two comments."""
        raw = "<!-- your words\ntemplate: a\n-->\nmiddle\n<!-- your words\ntemplate: b\n-->"
        found, rest = find(raw)
        assert found is not None and found.template == "a"
        assert "middle" in rest


class TestWrittenHash:
    def test_it_is_sixteen_hex_characters_and_ignores_spacing_noise(self) -> None:
        """Catches a hash that is not the shared content hash: a re-wrapped paragraph
        would read as edited by hand and lose its fields' link to it."""
        digest = written_hash("para  one", ("a", "b"))
        assert len(digest) == 16 and int(digest, 16) >= 0
        assert digest == written_hash("para one", ("a", "b"))

    def test_a_tag_change_changes_the_hash(self) -> None:
        """Catches hashing the paragraph alone: tags are embedded too, so an edit
        to them makes the paragraph stale."""
        assert written_hash("p", ("a",)) != written_hash("p", ("b",))


class TestPolished:
    def test_a_block_written_before_polish_existed_reads_as_unpolished(self) -> None:
        """Catches a reader that needs the new line: every story saved last week would break."""
        found = find("<!-- your words\ntemplate: t\nproblem: x\nwritten: w\n-->")[0]
        assert found == Words("t", {"problem": "x"}, "w", "")

    def test_the_line_is_written_after_written_and_only_when_set(self) -> None:
        """Catches a writer that adds an empty `polished:` to every story, rewriting files
        nobody polished."""
        assert "polished" not in encode(Words("t", {"role": "a"}, "w"))
        lines = encode(Words("t", {"role": "a"}, "w", "p1")).split("\n")
        assert lines[-3:] == ["written: w", "polished: p1", "-->"]

    def test_it_is_read_back_as_itself_and_not_as_an_answer(self) -> None:
        """Catches a reader that leaves `polished` among the fields: the next save would
        refuse it as reserved, or hash the hash."""
        words = Words("t", {"role": "a"}, "w", "p1")
        assert find(encode(words))[0] == words

    def test_a_field_named_polished_is_refused(self) -> None:
        """Catches an answer that would overwrite the state on the next read."""
        with pytest.raises(ValueError, match="reserved"):
            encode(Words("t", {"polished": "x"}, "w"))

    def test_the_answers_hash_ignores_order_and_blank_answers(self) -> None:
        """Catches a hash of the dict as it comes: the form saves fields in template order and
        writes empty ones, so every polished story would read as changed after one save."""
        saved = {"role": "led", "problem": "slow"}
        assert answers_hash(saved) == answers_hash(
            {"problem": "slow", "role": "led", "result": "  "}
        )

    def test_the_answers_hash_follows_which_answer_says_what(self) -> None:
        """Catches hashing the values alone: moving a sentence from "role" to "result" is a
        change the prose was not written from."""
        assert answers_hash({"role": "a"}) != answers_hash({"result": "a"})
