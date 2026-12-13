"""What a stored CV records about itself.

A PDF on disk is not reusable on its own: nothing in it says which posting it
was aimed at, which profile it was built from, or which template laid it out.
The manifest is what makes "reuse this" a decision rather than a guess.
"""

from lazyapply_core.domain import CvManifest, ManifestBullet, Role


def manifest(**overrides: object) -> CvManifest:
    fields: dict[str, object] = {
        "plan_key": "a" * 16,
        "role_id": "207aace0a6157aff",
        "role_title": "Senior Full-Stack Engineer",
        "company": "Meridian Systems",
        "role": Role(
            role_id="207aace0a6157aff",
            title="Senior Full-Stack Engineer",
            company="Meridian Systems",
            raw_text="posting",
            requirements=(),
        ),
        "profile_version": "f9bf16560de73b1e",
        "template_version": 1,
        "created_at": "2026-11-23T20:04:00Z",
        "bullets": [
            ManifestBullet(
                requirement_id="react_production",
                evidence_id="ev_northwind__real-time-trading-dashboard",
                position_key="b" * 16,
            )
        ],
    }
    return CvManifest.model_validate(fields | overrides)


class TestInvalidation:
    def test_the_profile_version_is_recorded(self) -> None:
        """ "profile_version and template_version correctly invalidate every
        stored CV when the profile or the template changes." A manifest
        without it cannot tell a current CV from one built before the user
        corrected a date."""
        assert manifest().profile_version == "f9bf16560de73b1e"

    def test_the_template_version_is_recorded(self) -> None:
        assert manifest().template_version == 1


class TestProvenance:
    def test_the_posting_is_named_in_words_as_well_as_by_id(self) -> None:
        """A role_id is a hash. "Reuse the CV you made for Meridian Systems?"
        needs the title and the company. Catches a manifest that stores the
        id alone, which is unreadable in exactly the moment it is needed."""
        assert manifest().role_title == "Senior Full-Stack Engineer"
        assert manifest().company == "Meridian Systems"

    def test_every_bullet_records_the_position_key_it_came_from(self) -> None:
        """So a stored CV can say which of its positions a bullet-cache entry
        belongs to. Catches a manifest that records text, which would
        duplicate the PDF's content without adding provenance."""
        assert manifest().bullets[0].position_key == "b" * 16

    def test_a_manifest_is_frozen(self) -> None:
        """It describes something already written to disk. Catches a mutable
        model, where a later edit would silently describe a PDF that no
        longer matches."""
        import pytest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            manifest().plan_key = "c" * 16  # type: ignore[misc]


class TestRoundTrip:
    def test_a_manifest_survives_json(self) -> None:
        """It is written and read as a file. Catches a field whose type does
        not serialise -- the reason created_at is a string here rather than a
        datetime."""
        assert CvManifest.model_validate_json(manifest().model_dump_json()) == manifest()


class TestRole:
    def test_the_role_survives_a_json_round_trip(self) -> None:
        """Catches a manifest that keeps only the role's id: a revision then
        depends on a cache the user may have cleared, and cannot read the
        requirements it must keep covered."""
        original = manifest()

        restored = CvManifest.model_validate_json(original.model_dump_json())

        assert restored.role == original.role


class TestParent:
    def test_a_manifest_written_before_revisions_has_no_parent(self) -> None:
        """Catches a required ``parent``: every CV already on disk would stop
        parsing, and the store would treat the whole cache as a miss."""
        assert manifest().parent is None

    def test_the_parent_survives_a_round_trip(self) -> None:
        """Catches a parent that is dropped on write, which would make undo
        after a restart refuse a version it can plainly go back from."""
        again = CvManifest.model_validate_json(manifest(parent=1).model_dump_json())

        assert again.parent == 1
