"""Loading profile.json — the hard facts.

These never pass through retrieval and are never paraphrased by a model, so
the only thing that can corrupt them is a bad file. Validation is therefore
strict and the errors name the field.
"""

import json
from pathlib import Path

import pytest

from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.domain import MAX_LINKS, Education, Profile
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.profile import (
    load_profile,
    profile_id_for,
    profile_version,
    unmatched_positions,
)

EXAMPLE = REPO_ROOT / "data/example/profile.json"


def write(path: Path, **overrides: object) -> Path:
    data = json.loads(EXAMPLE.read_text()) | overrides
    target = path / "profile.json"
    target.write_text(json.dumps(data))
    return target


class TestLoading:
    def test_loads_the_committed_example(self) -> None:
        assert load_profile(EXAMPLE).name == "Dana Levi"

    def test_reads_nested_structures(self) -> None:
        profile = load_profile(EXAMPLE)
        assert profile.education[0].institution == "Technion"
        assert profile.positions[0].end == "present"
        assert "TypeScript" in profile.stack

    def test_links_are_parsed_in_the_order_the_profile_lists_them(self) -> None:
        """Order is the author's call and the contact line prints it as given,
        so this pins the sequence rather than the set. A set would pass an
        implementation that sorted the links alphabetically -- which would
        quietly reorder everyone's header."""
        labels = [link.label for link in load_profile(EXAMPLE).links]
        assert labels == ["LinkedIn", "GitHub", "Website"]


class TestFailsLoudly:
    def test_missing_file_names_the_path(self, tmp_path: Path) -> None:
        with pytest.raises(ParseError, match=r"profile\.json"):
            load_profile(tmp_path / "profile.json")

    def test_invalid_json_is_reported_as_such(self, tmp_path: Path) -> None:
        bad = tmp_path / "profile.json"
        bad.write_text("{not json")
        with pytest.raises(ParseError, match="not valid JSON"):
            load_profile(bad)

    def test_rejects_a_malformed_email(self, tmp_path: Path) -> None:
        with pytest.raises(ParseError, match="email"):
            load_profile(write(tmp_path, email="not-an-email"))

    def test_rejects_a_malformed_date(self, tmp_path: Path) -> None:
        with pytest.raises(ParseError, match="graduated"):
            load_profile(
                write(
                    tmp_path,
                    education=[{"degree": "B.Sc.", "institution": "X", "graduated": "2018-13"}],
                )
            )

    def test_rejects_a_missing_required_field(self, tmp_path: Path) -> None:
        data = json.loads(EXAMPLE.read_text())
        del data["name"]
        target = tmp_path / "profile.json"
        target.write_text(json.dumps(data))
        with pytest.raises(ParseError, match="name"):
            load_profile(target)


class TestProfileVersion:
    """Cached fit reports are keyed on (profile_version, role_id). Editing
    your profile must invalidate them; reformatting the file must not."""

    def test_is_stable_across_reloads(self) -> None:
        assert profile_version(load_profile(EXAMPLE)) == profile_version(load_profile(EXAMPLE))

    def test_changes_when_a_fact_changes(self, tmp_path: Path) -> None:
        original = profile_version(load_profile(EXAMPLE))
        edited = profile_version(load_profile(write(tmp_path, headline="Staff Engineer")))
        assert original != edited

    def test_ignores_key_order_and_whitespace(self, tmp_path: Path) -> None:
        data = json.loads(EXAMPLE.read_text())
        reordered = tmp_path / "profile.json"
        reordered.write_text(json.dumps(dict(reversed(list(data.items()))), indent=8))
        assert profile_version(load_profile(reordered)) == profile_version(load_profile(EXAMPLE))

    def test_is_short_enough_to_read(self) -> None:
        assert len(profile_version(load_profile(EXAMPLE))) == 16


class TestLookingFor:
    def test_a_profile_without_the_list_still_loads(self, tmp_path: Path) -> None:
        """Catches a required field, which breaks every existing profile."""
        data = json.loads(EXAMPLE.read_text())
        data.pop("looking_for", None)
        target = tmp_path / "profile.json"
        target.write_text(json.dumps(data))

        assert load_profile(target).looking_for == ()

    def test_negative_years_are_rejected(self, tmp_path: Path) -> None:
        """Catches a typo that would silently switch the opening off."""
        target = write(tmp_path, looking_for=[{"title": "Engineer", "years": -1}])

        with pytest.raises(ParseError, match="years"):
            load_profile(target)

    def test_an_empty_title_is_rejected(self, tmp_path: Path) -> None:
        """Catches a summary that opens " with 8+ years of experience"."""
        target = write(tmp_path, looking_for=[{"title": " ", "years": 8}])

        with pytest.raises(ParseError, match="title"):
            load_profile(target)


class TestProfileId:
    def test_profile_requires_a_profile_id(self, tmp_path: Path) -> None:
        """Catches a profile_id with a default, which would let two profiles
        silently share the empty id and see each other's evidence."""
        data = json.loads(EXAMPLE.read_text())
        del data["profile_id"]
        (tmp_path / "profile.json").write_text(json.dumps(data))
        with pytest.raises(ParseError, match="profile_id"):
            load_profile(tmp_path / "profile.json")

    @pytest.mark.parametrize("bad", ["Dana Levi", "", "dana_levi", "-dana"])
    def test_profile_id_must_be_a_lowercase_slug(self, tmp_path: Path, bad: str) -> None:
        """Catches a plain ``str`` field, which would let a space reach a
        Qdrant filter and a cache path."""
        target = write(tmp_path, profile_id=bad)
        with pytest.raises(ParseError, match="profile_id"):
            load_profile(target)

    def test_profile_id_for_reads_the_settings_profile(self) -> None:
        """Catches a helper that derives the id from the directory name or a
        hard-coded value instead of the profile the settings point at."""
        settings = load_settings(data_dir=REPO_ROOT / "data/example")
        assert profile_id_for(settings) == "dana-levi"


class TestHardFactsSchema:
    def test_honours_is_optional_and_kept(self) -> None:
        """Catches an honours field that is required (every stored profile
        would stop loading) or one that is dropped on validation."""
        edu = Education(
            degree="B.Sc", institution="Technion", graduated="2018-06", honours="cum laude"
        )
        assert edu.honours == "cum laude"
        assert Education(degree="B.Sc", institution="Technion", graduated="2018-06").honours == ""

    def test_location_may_be_left_out(self) -> None:
        """Catches a location that is still required: a profile written by the
        form with no location would be refused at load."""
        raw = json.loads(EXAMPLE.read_text())
        del raw["location"]
        assert Profile.model_validate(raw).location == ""

    def test_a_hand_edited_blank_company_is_refused_naming_the_field(self, tmp_path: Path) -> None:
        """Catches a model that takes "" for a required text fact, so a blank
        employer loads and prints on every CV."""
        raw = json.loads(EXAMPLE.read_text())
        raw["positions"][0]["company"] = ""
        path = tmp_path / "profile.json"
        path.write_text(json.dumps(raw))
        with pytest.raises(ParseError, match="company"):
            load_profile(path)

    def test_a_sixth_link_is_refused_naming_links(self, tmp_path: Path) -> None:
        """Catches a cap enforced only in the form: a hand-edited profile.json
        with too many links would load and overflow the one-line header."""
        raw = json.loads(EXAMPLE.read_text())
        raw["links"] = [
            {"label": f"L{i}", "url": f"https://e{i}.example"} for i in range(MAX_LINKS + 1)
        ]
        path = tmp_path / "profile.json"
        path.write_text(json.dumps(raw))
        with pytest.raises(ParseError, match=rf"links.*at most {MAX_LINKS}"):
            load_profile(path)

    def test_five_links_load(self, tmp_path: Path) -> None:
        """Catches an off-by-one cap (max_length=MAX_LINKS - 1) that refuses
        exactly the number of links the header is sized for."""
        raw = json.loads(EXAMPLE.read_text())
        raw["links"] = [
            {"label": f"L{i}", "url": f"https://e{i}.example"} for i in range(MAX_LINKS)
        ]
        path = tmp_path / "profile.json"
        path.write_text(json.dumps(raw))
        assert len(load_profile(path).links) == MAX_LINKS


class TestUnmatchedPositions:
    def test_names_those_with_no_evidence(self) -> None:
        """Catches a check that compares raw company names to evidence ids, or
        reports every position, instead of the slug match the composer uses."""
        profile = load_profile(EXAMPLE)
        renamed = profile.model_copy(
            update={
                "positions": (
                    profile.positions[0].model_copy(update={"company": "Contoso Ltd"}),
                    profile.positions[1],
                )
            }
        )
        evidence = load_evidence_dir(EXAMPLE.parent / "evidence")
        assert [p.company for p in unmatched_positions(renamed, evidence)] == ["Contoso Ltd"]
        assert unmatched_positions(profile, evidence) == ()
