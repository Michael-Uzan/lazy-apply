"""Parsing an evidence markdown file into Evidence objects."""

from textwrap import dedent

import pytest

from lazyapply_core.hashing import content_hash
from lazyapply_core.ingest.parser import ParseError, parse_evidence

DOC = dedent("""\
    ---
    company: Northwind Trading
    role: Senior Full-Stack Engineer
    start: 2022-03
    end: present
    ---

    ## Real-time trading dashboard
    tags: [react, typescript]

    Rebuilt the dashboard as a React application.
    Time-to-interactive went from 4.2s to 900ms.

    ## GraphQL federation
    tags: [graphql, nodejs]

    Unified four services behind a federated schema.
    """)


def parse(text: str = DOC, source_file: str = "evidence/northwind.md"):
    return parse_evidence(text, source_file=source_file)


class TestHappyPath:
    def test_one_evidence_per_heading(self) -> None:
        assert len(parse()) == 2

    def test_evidence_id_combines_file_and_title(self) -> None:
        assert parse()[0].evidence_id == "ev_northwind__real-time-trading-dashboard"

    def test_front_matter_applies_to_every_block(self) -> None:
        for ev in parse():
            assert ev.company == "Northwind Trading"
            assert ev.role == "Senior Full-Stack Engineer"
            assert ev.start == "2022-03"
            assert ev.end == "present"

    def test_tags_are_parsed(self) -> None:
        assert parse()[0].tags == ("react", "typescript")

    def test_body_excludes_the_heading_and_tags_line(self) -> None:
        body = parse()[0].body
        assert body.startswith("Rebuilt the dashboard")
        assert "tags:" not in body
        assert "##" not in body

    def test_composed_text_leads_with_company_and_title(self) -> None:
        composed = parse()[0].composed_text
        assert composed.startswith("Northwind Trading — Real-time trading dashboard")
        assert "react, typescript" in composed
        assert "Rebuilt the dashboard" in composed

    def test_content_hash_is_the_hash_of_composed_text(self) -> None:
        ev = parse()[0]
        assert ev.content_hash == content_hash(ev.composed_text)

    def test_source_file_is_recorded(self) -> None:
        assert parse()[0].source_file == "evidence/northwind.md"


class TestOptionalParts:
    def test_tags_line_is_optional(self) -> None:
        doc = dedent("""\
            ---
            company: Orchid Labs
            ---

            ## Mentoring
            Onboarded four junior engineers.
            """)
        ev = parse(doc, "evidence/orchid.md")[0]
        assert ev.tags == ()
        assert ev.body == "Onboarded four junior engineers."

    def test_dates_are_optional(self) -> None:
        doc = "---\ncompany: Orchid Labs\n---\n\n## Mentoring\nOnboarded engineers.\n"
        ev = parse(doc, "evidence/orchid.md")[0]
        assert ev.start is None
        assert ev.end is None


class TestFailsLoudly:
    @pytest.mark.parametrize("line", ["role: Lead: Senior Engineer", "start: 2022-13-45"])
    def test_front_matter_that_is_not_yaml_is_a_parse_error(self, line: str) -> None:
        """Catches the YAML library's own error escaping: nothing that reads evidence
        expects it, so one typo in an editor closed the TUI and the typing in it."""
        text = f"---\ncompany: Northwind\n{line}\n---\n\n## A\n\nBody.\n"
        with pytest.raises(ParseError, match=r"x\.md: front matter"):
            parse_evidence(text, source_file="x.md")

    def test_rejects_missing_front_matter(self) -> None:
        with pytest.raises(ParseError, match="front matter"):
            parse("## A heading\nSome prose.\n", "evidence/x.md")

    def test_rejects_file_with_no_blocks(self) -> None:
        with pytest.raises(ParseError, match="no '##' blocks"):
            parse("---\ncompany: X\n---\n\nJust prose, no heading.\n", "evidence/x.md")

    def test_rejects_duplicate_titles_in_one_file(self) -> None:
        doc = dedent("""\
            ---
            company: X
            ---

            ## Same title
            First body.

            ## Same title
            Second body.
            """)
        with pytest.raises(ParseError, match="duplicate"):
            parse(doc, "evidence/x.md")

    def test_rejects_block_with_empty_body(self) -> None:
        doc = "---\ncompany: X\n---\n\n## Empty block\n\n## Real block\nProse.\n"
        with pytest.raises(ParseError, match="empty body"):
            parse(doc, "evidence/x.md")

    def test_an_empty_block_names_its_heading_line(self) -> None:
        """Catches line numbers counted from the body, not the file: the front matter's
        lines would be missing and the owner would look at the wrong heading."""
        text = "---\ncompany: Acme\n---\n\n## First\nprose\n\n## Empty\n"
        with pytest.raises(ParseError, match=r"x\.md line 8: block 'Empty' has an empty body"):
            parse_evidence(text, source_file="x.md")

    def test_a_duplicate_title_names_the_line_of_the_second_heading(self) -> None:
        """Catches an error that names the first heading, or no line: the owner
        would open the wrong block and find nothing to fix."""
        text = "---\ncompany: X\n---\n\n## Same\nOne.\n\n## Same\nTwo.\n"
        with pytest.raises(ParseError, match=r"x\.md line 8: duplicate block title"):
            parse_evidence(text, source_file="x.md")

    def test_a_title_with_no_slug_characters_names_its_line(self) -> None:
        """Catches a slug failure that escapes as a bare ValueError with no
        file or line, which the CLI would show as a traceback."""
        text = "---\ncompany: X\n---\n\n## Fine\nOne.\n\n## ???\nTwo.\n"
        with pytest.raises(ParseError, match=r"x\.md line 8: .*no usable characters"):
            parse_evidence(text, source_file="x.md")

    def test_an_unclosed_words_block_is_refused_with_its_line(self) -> None:
        """Catches a block that only matches when closed: a hand edit that lost `-->`
        would put the owner's notes into the embedded text."""
        text = "---\ncompany: X\n---\n\n## S\nPara.\n<!-- your words\nproblem: secret\n"
        with pytest.raises(ParseError, match=r"x\.md line 5: block 'S' .*no closing -->"):
            parse_evidence(text, source_file="x.md")

    def test_rejects_invalid_date_in_front_matter(self) -> None:
        doc = "---\ncompany: X\nstart: 2022-13\n---\n\n## Block\nProse.\n"
        with pytest.raises(ParseError, match="2022-13"):
            parse(doc, "evidence/x.md")


PROJECT_DOC = dedent("""\
    ---
    kind: project
    name: Lazy Apply
    start: 2026-11
    end: present
    year: 2026
    tagline: grounded RAG fit engine
    ai: agentic
    links:
      Code: https://github.com/Michael-Uzan/lazy-apply
      App: https://lazy-apply.vercel.app
    ---

    ## Grounded RAG fit engine
    tags: [rag, qdrant, voyage]

    Built a citation-verified retrieval pipeline over hand-authored evidence.
    """)


class TestProjectEvidence:
    def parse_project(self):
        return parse_evidence(PROJECT_DOC, source_file="evidence/lazy-apply.md")

    def test_kind_is_project(self) -> None:
        from lazyapply_core.domain import EvidenceKind

        assert self.parse_project()[0].kind is EvidenceKind.PROJECT

    def test_name_replaces_company(self) -> None:
        ev = self.parse_project()[0]
        assert ev.name == "Lazy Apply"
        assert ev.company is None
        assert ev.context == "Lazy Apply"

    def test_links_are_parsed_in_order(self) -> None:
        links = self.parse_project()[0].links
        assert [link.label for link in links] == ["Code", "App"]
        assert str(links[0].url) == "https://github.com/Michael-Uzan/lazy-apply"

    def test_project_name_leads_the_composed_text(self) -> None:
        """The embedded text folds in the context, so a project matches on its name."""
        assert self.parse_project()[0].composed_text.startswith(
            "Lazy Apply — Grounded RAG fit engine"
        )

    def test_position_id_is_the_slugged_context(self) -> None:
        assert self.parse_project()[0].position_id == "lazy-apply"

    def test_employment_position_id_is_the_slugged_company(self) -> None:
        assert parse()[0].position_id == "northwind-trading"


class TestProjectErrors:
    def test_project_without_a_name_is_rejected(self) -> None:
        doc = PROJECT_DOC.replace("name: Lazy Apply\n", "")
        with pytest.raises(ParseError, match=r"project .* needs a 'name'"):
            parse_evidence(doc, source_file="evidence/lazy-apply.md")

    def test_unknown_kind_is_rejected(self) -> None:
        doc = PROJECT_DOC.replace("kind: project", "kind: hobby")
        with pytest.raises(ParseError, match="unknown kind 'hobby'"):
            parse_evidence(doc, source_file="evidence/lazy-apply.md")

    def test_malformed_links_are_rejected(self) -> None:
        doc = PROJECT_DOC.replace("https://lazy-apply.vercel.app", "not-a-url")
        with pytest.raises(ParseError, match="invalid link 'App'"):
            parse_evidence(doc, source_file="evidence/lazy-apply.md")


class TestProjectHeaderFacts:
    """The three facts a project heading shows beside its links."""

    def parse_project(self, doc: str = PROJECT_DOC):
        return parse_evidence(doc, source_file="evidence/lazy-apply.md")

    def test_year_tagline_and_ai_are_read_from_front_matter(self) -> None:
        """Catches a parser that drops the new keys, which would leave every
        project heading as bare as before with no error to say so."""
        from lazyapply_core.domain import AiKind

        ev = self.parse_project()[0]
        assert ev.year == "2026"
        assert ev.tagline == "grounded RAG fit engine"
        assert ev.ai is AiKind.AGENTIC

    def test_they_are_optional(self) -> None:
        """Catches making them required: ``data/michael`` projects written
        before the fields existed would stop ingesting."""
        doc = PROJECT_DOC.replace("year: 2026\n", "")
        doc = doc.replace("tagline: grounded RAG fit engine\n", "").replace("ai: agentic\n", "")
        ev = self.parse_project(doc)[0]
        assert (ev.year, ev.tagline, ev.ai) == (None, None, None)

    def test_an_unknown_ai_value_is_rejected(self) -> None:
        """Catches a free-text ``ai:`` field: a typo ("agnetic") would print on
        the CV, and a CV is read by someone who cannot ask what was meant."""
        doc = PROJECT_DOC.replace("ai: agentic", "ai: agnetic")
        with pytest.raises(ParseError, match="unknown ai 'agnetic'"):
            self.parse_project(doc)

    def test_a_year_that_is_not_four_digits_is_rejected(self) -> None:
        """Catches accepting ``year: 26``, which would print a two-digit year
        and sort before every real one."""
        with pytest.raises(ParseError, match="year"):
            self.parse_project(PROJECT_DOC.replace("year: 2026", "year: 26"))


class TestWordsBlock:
    def test_the_words_block_is_never_embedded(self) -> None:
        """Catches a parser that strips only the tags line: the raw notes would be
        searched and cited, the thing approach A exists to prevent."""
        text = (
            "---\ncompany: Acme\n---\n\n## S\ntags: [x]\n\nPara.\n\n"
            "<!-- your words\ntemplate: t\nproblem: secret notes\nwritten: h\n-->\n"
        )
        (ev,) = parse_evidence(text, source_file="a.md")
        assert "secret" not in ev.composed_text and ev.body == "Para."

    def test_a_story_that_is_only_a_words_block_has_an_empty_body(self) -> None:
        """Catches checking emptiness before the block is removed: a story with
        notes but no paragraph would embed nothing and pass."""
        text = "---\ncompany: Acme\n---\n\n## S\n<!-- your words\ntemplate: t\n-->\n"
        with pytest.raises(ParseError, match="empty body"):
            parse_evidence(text, source_file="a.md")

    def test_every_words_block_is_removed_not_just_the_first(self) -> None:
        """Catches stripping only the first block: a second one, from a paste or a
        merge, would be searched and cited."""
        block = "<!-- your words\ntemplate: t\nproblem: {}\nwritten: h\n-->\n"
        text = (
            f"---\ncompany: X\n---\n\n## S\nPara.\n\n{block.format('one')}\n{block.format('two')}"
        )
        (ev,) = parse_evidence(text, source_file="x.md")
        assert "one" not in ev.composed_text and "two" not in ev.composed_text


def test_a_crlf_files_titles_carry_no_carriage_return() -> None:
    """Catches a heading pattern that leaves the CR in the title: it would reach
    the screen, the id and every comparison against a title typed by hand."""
    text = "---\r\ncompany: A\r\n---\r\n\r\n## One\r\nFirst.\r\n\r\n## Two\r\nSecond.\r\n"
    parsed = parse_evidence(text, source_file="a.md")
    assert [ev.title for ev in parsed] == ["One", "Two"]


@pytest.mark.parametrize(
    ("front", "word"),
    [("company: '!!!'", "company"), ("kind: project\nname: '???'", "name")],
)
def test_a_company_or_name_with_no_slug_is_a_parse_error(front: str, word: str) -> None:
    """Catches a bare ValueError escaping the parser: every caller catches
    ParseError for 'something is wrong in this file', so a company of
    punctuation would crash a screen instead of being reported."""
    text = f"---\n{front}\n---\n\n## Story\n\nSome prose here.\n"

    with pytest.raises(ParseError, match=rf"odd\.md.*{word}"):
        parse_evidence(text, source_file="odd.md")


def test_a_tags_line_in_a_crlf_file_is_read_as_tags() -> None:
    """Catches a tags pattern that stops at ``\\r``: a file saved with Windows line endings
    would parse with no tags, and the tags line would leak into the prose and the text that
    is embedded."""
    text = "---\r\ncompany: A\r\nrole: B\r\nstart: 2020-01\r\nend: present\r\n---\r\n\r\n"
    text += "## One\r\ntags: [react, css]\r\n\r\nFirst.\r\n"

    story = parse_evidence(text, source_file="a.md")[0]

    assert story.tags == ("react", "css")
    assert "tags:" not in story.body and "\r" not in "".join(story.tags)
