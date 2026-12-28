"""Reading and writing one story at a time: the .md file is the only copy of the evidence."""

from __future__ import annotations

import dataclasses
import shutil
from pathlib import Path

import pytest

from lazyapply_core.config import REPO_ROOT
from lazyapply_core.ingest.parser import ParseError, parse_evidence
from lazyapply_core.ingest.words import Words, written_hash
from lazyapply_core.stories.file import (
    Story,
    StoryChangedError,
    StoryRefusedError,
    delete_story,
    hand_edited,
    new_story_file,
    read_story_file,
    save_story,
    stamped,
)

EXAMPLE = REPO_ROOT / "data/example/evidence"


def _copy_example(tmp_path: Path, name: str) -> Path:
    path = tmp_path / name
    shutil.copy(EXAMPLE / name, path)
    return path


def _blocks(data: bytes) -> list[bytes]:
    """The bytes of each story, cut at its ``## `` heading; the front matter is dropped."""
    parts = data.split(b"\n## ")
    return [b"## " + part for part in parts[1:]]


def test_saving_one_story_leaves_the_others_byte_for_byte(tmp_path: Path) -> None:
    """Catches a writer that re-serialises the whole file: an editor's spacing,
    comments and CRLF in untouched stories would be rewritten on every save."""
    path = _copy_example(tmp_path, "northwind.md")
    original = path.read_bytes()
    sf = read_story_file(path)
    edited = dataclasses.replace(sf.stories[1], paragraph="New prose.")
    save_story(path, edited, replacing=sf.stories[1].title, expected=sf.fingerprint)
    before, after = _blocks(original), _blocks(path.read_bytes())
    assert before[0] == after[0] and before[2] == after[2] and before[1] != after[1]
    assert original.split(b"## ")[0] == path.read_bytes().split(b"## ")[0]
    assert read_story_file(path).stories[1].paragraph == "New prose."


def test_untouched_stories_survive_crlf_and_comments(tmp_path: Path) -> None:
    """Catches a splice that normalises line endings or drops an editor's
    comment sitting in another story."""
    path = tmp_path / "crlf.md"
    text = (
        "---\r\ncompany: A\r\n---\r\n\r\n"
        "## One\r\n<!-- mine -->\r\nFirst.\r\n\r\n"
        "## Two\r\nSecond.\r\n"
    )
    path.write_bytes(text.encode())
    sf = read_story_file(path)
    edited = dataclasses.replace(sf.stories[1], paragraph="Changed.")
    save_story(path, edited, replacing=sf.stories[1].title, expected=sf.fingerprint)
    assert path.read_bytes().startswith(text.split("## Two")[0].encode())


def test_a_stale_fingerprint_writes_nothing(tmp_path: Path) -> None:
    """Catches a save that checks only that the file exists: an edit made in the
    editor meanwhile would be lost without a word."""
    path = _copy_example(tmp_path, "northwind.md")
    sf = read_story_file(path)
    path.write_text(path.read_text() + "\nedited outside\n")
    outside = path.read_bytes()
    with pytest.raises(StoryChangedError, match=r"northwind\.md changed since it was opened"):
        save_story(path, sf.stories[0], replacing=sf.stories[0].title, expected=sf.fingerprint)
    assert path.read_bytes() == outside


def test_a_duplicate_title_is_refused_naming_title(tmp_path: Path) -> None:
    """Catches validation after the write: the file would already hold two
    stories with one id, and the next launch would refuse to start."""
    path = _copy_example(tmp_path, "northwind.md")
    sf = read_story_file(path)
    clash = dataclasses.replace(sf.stories[1], title=sf.stories[0].title)
    before = path.read_bytes()
    with pytest.raises(StoryRefusedError) as raised:
        save_story(path, clash, replacing=sf.stories[1].title, expected=sf.fingerprint)
    assert raised.value.field == "title"
    assert "duplicate block title" in str(raised.value)
    assert path.read_bytes() == before


def test_an_empty_paragraph_is_refused_naming_paragraph(tmp_path: Path) -> None:
    """Catches a save that writes a story the parser calls empty: the file
    would fail to load on the next launch."""
    path = _copy_example(tmp_path, "northwind.md")
    sf = read_story_file(path)
    empty = dataclasses.replace(sf.stories[0], paragraph="  ")
    with pytest.raises(StoryRefusedError) as raised:
        save_story(path, empty, replacing=sf.stories[0].title, expected=sf.fingerprint)
    assert raised.value.field == "paragraph"


def test_prose_that_would_split_into_two_stories_is_refused(tmp_path: Path) -> None:
    """Catches trusting that the parser accepted the file: a paragraph with its
    own '## ' line parses fine, but as an extra story the owner never wrote."""
    path = _copy_example(tmp_path, "northwind.md")
    sf = read_story_file(path)
    sneaky = dataclasses.replace(sf.stories[0], paragraph="Intro.\n\n## Another\n\nMore.")
    before = path.read_bytes()
    with pytest.raises(StoryRefusedError) as raised:
        save_story(path, sneaky, replacing=sf.stories[0].title, expected=sf.fingerprint)
    assert raised.value.field == "paragraph"
    assert path.read_bytes() == before


def test_a_new_story_is_appended_after_a_blank_line(tmp_path: Path) -> None:
    """Catches an append glued to the last story's last line, which would make
    the new heading part of its prose."""
    path = _copy_example(tmp_path, "northwind.md")
    original = path.read_text()
    sf = read_story_file(path)
    story = Story("A new one", ("go",), "Wrote it.", None)
    save_story(path, story, replacing=None, expected=sf.fingerprint)
    text = path.read_text()
    assert text.startswith(original.rstrip())
    assert text.endswith("\n\n## A new one\ntags: [go]\n\nWrote it.\n")
    assert len(parse_evidence(text, source_file="northwind.md")) == 4


def test_a_story_keeps_its_words_block_through_a_save(tmp_path: Path) -> None:
    """Catches a writer that drops the 'your words' block: the owner's raw
    answers would be gone the first time the paragraph was saved."""
    path = _copy_example(tmp_path, "northwind.md")
    sf = read_story_file(path)
    words = Words("high-impact-work", {"problem": "Slow", "what you did": "A\nB"}, "x")
    story = stamped(Story("With words", ("go",), "Wrote it.", words))
    save_story(path, story, replacing=None, expected=sf.fingerprint)
    back = read_story_file(path).stories[-1]
    assert back.words == story.words
    assert back.words is not None and back.words.written == written_hash("Wrote it.", ("go",))
    assert "Slow" not in parse_evidence(path.read_text(), source_file="n.md")[-1].composed_text


def test_hand_edited_compares_the_stamp_to_the_paragraph(tmp_path: Path) -> None:
    """Catches a check that calls every story with words hand-edited, or none:
    the tab would overwrite a paragraph the owner fixed in an editor."""
    story = stamped(Story("T", ("a",), "Prose.", Words("t", {"k": "v"}, "")))
    assert not hand_edited(story)
    assert hand_edited(dataclasses.replace(story, paragraph="Prose, fixed."))
    assert not hand_edited(Story("T", (), "Prose.", None))


def test_deleting_one_story_leaves_the_rest(tmp_path: Path) -> None:
    """Catches a delete that cuts into the neighbour: the span must end at the
    next heading exactly."""
    path = _copy_example(tmp_path, "northwind.md")
    sf = read_story_file(path)
    new = delete_story(path, sf.stories[1].title, expected=sf.fingerprint)
    assert new is not None
    after = read_story_file(path)
    assert [story.title for story in after.stories] == [sf.stories[0].title, sf.stories[2].title]
    assert after.stories[1] == sf.stories[2]


def test_deleting_the_last_story_removes_the_file(tmp_path: Path) -> None:
    """Catches leaving front matter with no blocks, which the parser rejects, so
    every later launch would fail on a file the screen wrote."""
    path = tmp_path / "one.md"
    new_story_file(path, {"company": "A"}, Story("Only", (), "Prose.", None))
    sf = read_story_file(path)
    assert delete_story(path, "Only", expected=sf.fingerprint) is None
    assert not path.exists()


def test_a_new_file_refuses_to_overwrite(tmp_path: Path) -> None:
    """Catches a create that clobbers an existing file of the same name."""
    path = _copy_example(tmp_path, "northwind.md")
    before = path.read_bytes()
    with pytest.raises(StoryRefusedError) as raised:
        new_story_file(path, {"company": "A"}, Story("T", (), "P.", None))
    assert raised.value.field == "file"
    assert path.read_bytes() == before


def test_a_new_file_that_would_share_an_id_prefix_is_refused(tmp_path: Path) -> None:
    """Catches ignoring the folder: a_b.md and a-b.md slug alike, so their
    stories would share ids and the next ingest would collide."""
    new_story_file(tmp_path / "a_b.md", {"company": "A"}, Story("T", (), "P.", None))
    with pytest.raises(StoryRefusedError) as raised:
        new_story_file(tmp_path / "a-b.md", {"company": "A"}, Story("T", (), "P.", None))
    assert raised.value.field == "file"


def test_a_new_file_is_private_and_parses(tmp_path: Path) -> None:
    """Catches a new evidence file created world-readable, or with front matter
    the parser cannot read back."""
    path = tmp_path / "side.md"
    front = {"name": "Habits", "kind": "project", "year": 2025, "tagline": "Track: daily"}
    fingerprint = new_story_file(path, front, Story("Sync", ("go",), "Built it.", None))
    sf = read_story_file(path)
    assert sf.fingerprint == fingerprint
    assert sf.front["name"] == "Habits"
    assert path.stat().st_mode & 0o777 == 0o600


def test_saving_keeps_the_file_mode(tmp_path: Path) -> None:
    """Catches the atomic replace handing the file the default umask bits."""
    path = _copy_example(tmp_path, "northwind.md")
    path.chmod(0o640)
    sf = read_story_file(path)
    save_story(path, sf.stories[0], replacing=sf.stories[0].title, expected=sf.fingerprint)
    assert path.stat().st_mode & 0o777 == 0o640


def test_reading_a_file_the_parser_rejects_raises_its_error(tmp_path: Path) -> None:
    """Catches a reader more lenient than ingest: the tab would show a file the
    next ingest refuses."""
    path = tmp_path / "bad.md"
    path.write_text("no front matter\n")
    with pytest.raises(ParseError):
        read_story_file(path)


def test_a_title_of_only_punctuation_is_refused_naming_title(tmp_path: Path) -> None:
    """Catches a field mapping that keys on the slug's wording: a title with no
    usable characters must still mark the title box, not the whole file."""
    path = _copy_example(tmp_path, "northwind.md")
    sf = read_story_file(path)
    before = path.read_bytes()
    bad = dataclasses.replace(sf.stories[0], title="!!!")
    with pytest.raises(StoryRefusedError) as raised:
        save_story(path, bad, replacing=sf.stories[0].title, expected=sf.fingerprint)
    assert raised.value.field == "title"
    assert path.read_bytes() == before


def test_appending_to_a_crlf_file_leaves_the_last_story_untouched(tmp_path: Path) -> None:
    """Catches an append that strips the file's trailing whitespace: the last
    story's CRLF line end would be rewritten by a save that never touched it."""
    path = tmp_path / "crlf.md"
    text = "---\r\ncompany: A\r\n---\r\n\r\n## One\r\nFirst.\r\n"
    path.write_bytes(text.encode())
    sf = read_story_file(path)
    save_story(path, Story("Two", (), "Second.", None), replacing=None, expected=sf.fingerprint)
    assert path.read_bytes().startswith((text + "\r\n").encode())
    assert [story.title for story in read_story_file(path).stories] == ["One", "Two"]


def test_an_unclosed_words_block_in_prose_is_refused_naming_paragraph(tmp_path: Path) -> None:
    """Catches pointing the owner at the file for a fault in the paragraph they
    are typing: the paragraph box is the one to mark."""
    path = _copy_example(tmp_path, "northwind.md")
    sf = read_story_file(path)
    bad = dataclasses.replace(sf.stories[0], paragraph="Text <!-- your words\nnever closed")
    with pytest.raises(StoryRefusedError) as raised:
        save_story(path, bad, replacing=sf.stories[0].title, expected=sf.fingerprint)
    assert raised.value.field == "paragraph"


@pytest.mark.parametrize("tags", [("a]b",), ("ok", "x]")])
def test_a_tag_holding_a_bracket_is_refused_naming_tags(
    tmp_path: Path, tags: tuple[str, ...]
) -> None:
    """Catches a refusal blamed on the paragraph: the owner would hunt for a problem in
    prose that is fine, when the ``]`` they typed in the tags box is what cannot be read
    back from ``tags: [...]``."""
    path = _copy_example(tmp_path, "northwind.md")
    sf = read_story_file(path)
    before = path.read_bytes()
    bad = dataclasses.replace(sf.stories[0], tags=tags)
    with pytest.raises(StoryRefusedError, match=r"\]") as raised:
        save_story(path, bad, replacing=sf.stories[0].title, expected=sf.fingerprint)
    assert raised.value.field == "tags"
    assert path.read_bytes() == before


def _crlf_file(tmp_path: Path) -> Path:
    path = tmp_path / "crlf.md"
    text = (
        "---\r\ncompany: A\r\nrole: B\r\nstart: 2020-01\r\nend: present\r\n---\r\n\r\n"
        "## One\r\nFirst.\r\n\r\n"
        "## Two\r\nSecond.\r\n\r\n"
        "## Three\r\nThird.\r\n"
    )
    path.write_bytes(text.encode())
    return path


def _no_bare_newline(data: bytes) -> bool:
    return data.count(b"\n") == data.count(b"\r\n")


def test_a_story_written_into_a_crlf_file_keeps_every_line_ending(tmp_path: Path) -> None:
    """Catches a writer that emits ``\\n`` for the story it writes: the owner's CRLF file
    would be left with mixed endings, and the editor would flag a change on every line."""
    path = _crlf_file(tmp_path)
    sf = read_story_file(path)
    edited = Story("Two", ("go",), "Line one.\n\nLine two.", None)
    fingerprint = save_story(path, edited, replacing="Two", expected=sf.fingerprint)
    assert _no_bare_newline(path.read_bytes())
    sf = read_story_file(path)
    save_story(path, Story("Four", (), "Fourth.", None), replacing=None, expected=sf.fingerprint)
    assert _no_bare_newline(path.read_bytes())
    assert [s.title for s in read_story_file(path).stories] == ["One", "Two", "Three", "Four"]
    assert fingerprint


def test_a_delete_in_a_crlf_file_keeps_every_line_ending(tmp_path: Path) -> None:
    """Catches a delete that re-ends the file with a bare ``\\n`` after trimming the last
    story's trailing blank lines."""
    path = _crlf_file(tmp_path)
    sf = read_story_file(path)
    delete_story(path, "Three", expected=sf.fingerprint)
    assert _no_bare_newline(path.read_bytes()) and path.read_bytes().endswith(b"Second.\r\n")
