"""Role text -> structured, checkable requirements.

The highest-leverage call in the pipeline. Misclassifying "fintech a plus" as
a must-have drags a good candidate to SKIP, so the extraction result is
validated hard and cached forever by role hash.
"""

from pathlib import Path

import pytest

from conftest import EXAMPLE_CACHE, EXAMPLE_DIR
from lazyapply_core.config import REPO_ROOT, Settings
from lazyapply_core.domain import RequirementCategory, RequirementKind
from lazyapply_core.models import reading_tag
from lazyapply_core.retrieve import build_extractor
from lazyapply_core.retrieve.fake import FakeExtractor
from lazyapply_core.retrieve.requirements import ExtractionError, extract_role
from lazyapply_core.retrieve.schema import ExtractedRequirement, ExtractedRole
from stage_fixtures import RaisingClient

ROLE_TEXT = (REPO_ROOT / "data/example/roles/strong-match.txt").read_text()


def extracted(*reqs: ExtractedRequirement) -> ExtractedRole:
    return ExtractedRole(
        title="Senior Full-Stack Engineer", company="Meridian", requirements=list(reqs)
    )


def req(rid: str, kind: RequirementKind = RequirementKind.MUST_HAVE) -> ExtractedRequirement:
    return ExtractedRequirement(
        id=rid, text=f"Did {rid}", kind=kind, category=RequirementCategory.SKILL
    )


class TestMapping:
    def test_builds_a_role_with_the_extracted_fields(self, tmp_path: Path) -> None:
        role = extract_role(
            ROLE_TEXT, extractor=FakeExtractor(extracted(req("react"))), cache_dir=tmp_path
        )
        assert role.title == "Senior Full-Stack Engineer"
        assert role.company == "Meridian"
        assert [r.id for r in role.requirements] == ["react"]

    def test_keeps_the_raw_text(self, tmp_path: Path) -> None:
        role = extract_role(
            ROLE_TEXT, extractor=FakeExtractor(extracted(req("react"))), cache_dir=tmp_path
        )
        assert role.raw_text == ROLE_TEXT

    def test_role_id_is_the_hash_of_the_raw_text(self, tmp_path: Path) -> None:
        from lazyapply_core.hashing import content_hash

        role = extract_role(
            ROLE_TEXT, extractor=FakeExtractor(extracted(req("react"))), cache_dir=tmp_path
        )
        assert role.role_id == content_hash(ROLE_TEXT)

    def test_splits_must_haves_from_nice_to_haves(self, tmp_path: Path) -> None:
        role = extract_role(
            ROLE_TEXT,
            extractor=FakeExtractor(
                extracted(req("react"), req("fintech", RequirementKind.NICE_TO_HAVE))
            ),
            cache_dir=tmp_path,
        )
        assert [r.id for r in role.must_haves] == ["react"]
        assert [r.id for r in role.nice_to_haves] == ["fintech"]


class TestValidation:
    def test_rejects_an_extraction_with_no_requirements(self, tmp_path: Path) -> None:
        with pytest.raises(ExtractionError, match="no requirements"):
            extract_role(ROLE_TEXT, extractor=FakeExtractor(extracted()), cache_dir=tmp_path)

    def test_rejects_an_extraction_with_no_must_haves(self, tmp_path: Path) -> None:
        """Coverage divides by the must-have count; zero would be undefined,
        and a posting with no hard requirement is a misread, not a real role."""
        with pytest.raises(ExtractionError, match="no must-have"):
            extract_role(
                ROLE_TEXT,
                extractor=FakeExtractor(extracted(req("x", RequirementKind.NICE_TO_HAVE))),
                cache_dir=tmp_path,
            )

    def test_rejects_duplicate_requirement_ids(self, tmp_path: Path) -> None:
        with pytest.raises(ExtractionError, match="duplicate"):
            extract_role(
                ROLE_TEXT,
                extractor=FakeExtractor(extracted(req("react"), req("react"))),
                cache_dir=tmp_path,
            )

    def test_rejects_empty_role_text(self, tmp_path: Path) -> None:
        with pytest.raises(ExtractionError, match="empty"):
            extract_role("   ", extractor=FakeExtractor(extracted(req("x"))), cache_dir=tmp_path)


class TestCaching:
    def test_first_call_reaches_the_extractor(self, tmp_path: Path) -> None:
        fake = FakeExtractor(extracted(req("react")))
        extract_role(ROLE_TEXT, extractor=fake, cache_dir=tmp_path)
        assert fake.calls == 1

    def test_second_call_does_not(self, tmp_path: Path) -> None:
        fake = FakeExtractor(extracted(req("react")))
        extract_role(ROLE_TEXT, extractor=fake, cache_dir=tmp_path)
        extract_role(ROLE_TEXT, extractor=fake, cache_dir=tmp_path)
        assert fake.calls == 1

    def test_cached_role_is_identical(self, tmp_path: Path) -> None:
        fake = FakeExtractor(extracted(req("react"), req("ts", RequirementKind.NICE_TO_HAVE)))
        first = extract_role(ROLE_TEXT, extractor=fake, cache_dir=tmp_path)
        assert extract_role(ROLE_TEXT, extractor=fake, cache_dir=tmp_path) == first

    def test_a_different_role_is_a_cache_miss(self, tmp_path: Path) -> None:
        fake = FakeExtractor(extracted(req("react")))
        extract_role(ROLE_TEXT, extractor=fake, cache_dir=tmp_path)
        extract_role("A different posting entirely.", extractor=fake, cache_dir=tmp_path)
        assert fake.calls == 2

    def test_whitespace_changes_do_not_bust_the_cache(self, tmp_path: Path) -> None:
        """Reflowing a pasted posting must not pay for a second extraction."""
        fake = FakeExtractor(extracted(req("react")))
        extract_role(ROLE_TEXT, extractor=fake, cache_dir=tmp_path)
        extract_role(ROLE_TEXT.replace("\n", "\n\n"), extractor=fake, cache_dir=tmp_path)
        assert fake.calls == 1

    def test_survives_a_new_process(self, tmp_path: Path) -> None:
        extract_role(
            ROLE_TEXT, extractor=FakeExtractor(extracted(req("react"))), cache_dir=tmp_path
        )
        second = FakeExtractor(extracted(req("react")))
        extract_role(ROLE_TEXT, extractor=second, cache_dir=tmp_path)
        assert second.calls == 0

    def test_an_unstored_extraction_leaves_no_file(self, tmp_path: Path) -> None:
        """Catches a canned extraction written under the posting's own hash: the
        next real run would trust it and judge requirements nobody asked for."""
        canned = FakeExtractor(extracted(req("canned")))
        extract_role(ROLE_TEXT, extractor=canned, cache_dir=tmp_path, store=False)
        assert list(tmp_path.rglob("*")) == []

        real = FakeExtractor(ExtractedRole(title="Real", company=None, requirements=[req("react")]))
        assert extract_role(ROLE_TEXT, extractor=real, cache_dir=tmp_path).title == "Real"

    def test_an_unstored_run_still_reads_what_is_stored(self, tmp_path: Path) -> None:
        """Catches turning the cache off altogether: a ``--fake`` run over the
        committed extractions has to see their real requirement ids."""
        extract_role(
            ROLE_TEXT, extractor=FakeExtractor(extracted(req("react"))), cache_dir=tmp_path
        )
        canned = FakeExtractor(extracted(req("canned")))

        role = extract_role(ROLE_TEXT, extractor=canned, cache_dir=tmp_path, store=False)

        assert [r.id for r in role.requirements] == ["react"]


class TestWhoReadIt:
    """The stored reading names the kind of model it came from."""

    def test_a_posting_read_by_opus_is_read_again_by_sonnet(self, tmp_path: Path) -> None:
        """Catches a file named by the posting alone: another model chosen for reading would
        change nothing for a posting already read, and nothing would say so."""
        opus = FakeExtractor(extracted(req("by_opus")), cache_tag=reading_tag("opus"))
        sonnet = FakeExtractor(extracted(req("by_sonnet")), cache_tag=reading_tag("sonnet"))

        extract_role(ROLE_TEXT, extractor=opus, cache_dir=tmp_path)
        role = extract_role(ROLE_TEXT, extractor=sonnet, cache_dir=tmp_path)

        assert [r.id for r in role.requirements] == ["by_sonnet"]
        assert (opus.calls, sonnet.calls) == (1, 1)

    def test_going_back_costs_nothing(self, tmp_path: Path) -> None:
        """Catches one file per posting written over by whoever read it last."""
        opus = FakeExtractor(extracted(req("by_opus")), cache_tag=reading_tag("opus"))
        sonnet = FakeExtractor(extracted(req("by_sonnet")), cache_tag=reading_tag("sonnet"))

        for extractor in (opus, sonnet):
            extract_role(ROLE_TEXT, extractor=extractor, cache_dir=tmp_path)
        role = extract_role(ROLE_TEXT, extractor=opus, cache_dir=tmp_path)

        assert [r.id for r in role.requirements] == ["by_opus"]
        assert opus.calls == 1

    @pytest.mark.parametrize(
        ("value", "tag"),
        [
            ("opus", ""),
            ("claude-opus-5-6", ""),
            ("sonnet", "sonnet"),
            ("claude-sonnet-5-6", "sonnet"),
            ("claude-3-5-haiku-20241022", "haiku"),
            ("claude-fable-5-2", "claude-fable-5-2"),
        ],
    )
    def test_a_new_version_reuses_the_reading(self, value: str, tag: str) -> None:
        """Catches the exact name in the file's name: an app update would read every posting
        again, and the requirements a stored verdict stands on would change unasked."""
        assert reading_tag(value) == tag

    @pytest.mark.parametrize("posting", ["strong-match.txt", "bad-match.txt"])
    def test_the_committed_example_readings_are_found(self, posting: str) -> None:
        """Catches a tag for ``opus``: the two committed readings, and every one stored before
        there was a choice, would be paid for again."""
        client = RaisingClient(AssertionError("Claude was asked"))
        extractor = build_extractor(Settings(extraction_model="opus"), client=client)

        role = extract_role(
            (EXAMPLE_DIR / "roles" / posting).read_text(),
            extractor=extractor,
            cache_dir=EXAMPLE_CACHE,
        )

        assert role.requirements and not client.calls

    def test_the_real_extractor_names_the_model_chosen(self) -> None:
        """Catches the tag worked out for the fakes and never by the one that reads."""
        extractor = build_extractor(Settings(extraction_model="haiku"), client=object())

        assert extractor.cache_tag == "haiku"
