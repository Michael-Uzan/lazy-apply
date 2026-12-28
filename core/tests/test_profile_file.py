"""Writing profile.json back: the file is the truth, so a save must not lose what an
editor or a hand edit put there, and must not overwrite what changed underneath it."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from lazyapply_core.config import REPO_ROOT
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.profile_file import ProfileChangedError, fingerprint, save_profile

EXAMPLE = REPO_ROOT / "data/example/profile.json"


def copy_example_profile(tmp_path: Path) -> Path:
    path = tmp_path / "profile.json"
    shutil.copy(EXAMPLE, path)
    return path


def test_round_trip_keeps_every_fact(tmp_path: Path) -> None:
    """Catches a dump that drops or renames a field (a current position's end,
    a link, the id): the profile that comes back would differ from the one saved."""
    path = copy_example_profile(tmp_path)
    before = load_profile(path)
    save_profile(path, before, expected=fingerprint(path))
    assert load_profile(path) == before


def test_unknown_keys_survive_a_save(tmp_path: Path) -> None:
    """Catches a save that rewrites the file from the model alone, silently
    deleting a key the user added by hand."""
    path = copy_example_profile(tmp_path)
    raw = json.loads(path.read_text())
    raw["notes"] = "keep me"
    path.write_text(json.dumps(raw))
    save_profile(path, load_profile(path), expected=fingerprint(path))
    assert json.loads(path.read_text())["notes"] == "keep me"


def test_a_known_key_emptied_since_reading_is_removed(tmp_path: Path) -> None:
    """Catches laying the raw file over the dump: an old phone number would
    come back after the user cleared it."""
    path = copy_example_profile(tmp_path)
    assert "phone" in json.loads(path.read_text())
    cleared = load_profile(path).model_copy(update={"phone": ""})
    save_profile(path, cleared, expected=fingerprint(path))
    assert "phone" not in json.loads(path.read_text())


def test_a_file_changed_since_opening_is_not_overwritten(tmp_path: Path) -> None:
    """Catches a save that never compares, so an editor's change made while the
    screen was open is lost without a word."""
    path = copy_example_profile(tmp_path)
    seen = fingerprint(path)
    path.write_text(path.read_text().replace("Dana Levi", "Dana L."))
    with pytest.raises(ProfileChangedError, match="reload"):
        save_profile(path, load_profile(path), expected=seen)
    assert "Dana L." in path.read_text()


def test_non_ascii_is_written_as_itself(tmp_path: Path) -> None:
    """Catches json.dumps defaults: a Hebrew name becomes \\u escapes, which a
    person editing the file by hand cannot read."""
    path = copy_example_profile(tmp_path)
    renamed = load_profile(path).model_copy(update={"name": "דנה לוי"})
    save_profile(path, renamed, expected=fingerprint(path))
    assert "דנה לוי" in path.read_text(encoding="utf-8")
    assert load_profile(path) == renamed


def test_empty_defaults_are_left_out_of_the_file(tmp_path: Path) -> None:
    """Catches a dump that writes every default, so a profile with no honours
    or phone fills the file with empty strings the user never typed."""
    path = copy_example_profile(tmp_path)
    profile = load_profile(path).model_copy(update={"phone": ""})
    save_profile(path, profile, expected=fingerprint(path))
    text = path.read_text()
    assert '"honours"' not in text
    assert '"phone"' not in text


def test_returns_the_new_fingerprint(tmp_path: Path) -> None:
    """Catches returning the old fingerprint (or none): the screen's second save
    would then be refused as a conflict with its own first save."""
    path = copy_example_profile(tmp_path)
    profile = load_profile(path)
    fresh = save_profile(path, profile, expected=fingerprint(path))
    assert fresh == fingerprint(path)
    save_profile(path, profile, expected=fresh)


def test_the_file_ends_with_a_newline_and_is_indented(tmp_path: Path) -> None:
    """Catches a compact or newline-less write, which makes every save a
    whole-file diff in an editor or git."""
    path = copy_example_profile(tmp_path)
    save_profile(path, load_profile(path), expected=fingerprint(path))
    text = path.read_text()
    assert text.endswith("}\n")
    assert '\n  "name"' in text


def test_an_untouched_save_leaves_url_spelling_alone(tmp_path: Path) -> None:
    """Catches the validator's rewrite of a bare-host URL (a trailing slash
    added) reaching the file, so saving without editing changes every link."""
    path = copy_example_profile(tmp_path)
    before = json.loads(path.read_text())
    save_profile(path, load_profile(path), expected=fingerprint(path))
    after = json.loads(path.read_text())
    assert after["links"] == before["links"]
    assert after["positions"] == before["positions"]


def test_a_whitespace_only_outside_edit_is_detected(tmp_path: Path) -> None:
    """Catches a fingerprint that normalises whitespace: an editor changing
    "Dana  Levi" to "Dana Levi" would be overwritten without a conflict."""
    path = copy_example_profile(tmp_path)
    path.write_text(path.read_text().replace("Dana Levi", "Dana  Levi"))
    seen = fingerprint(path)
    path.write_text(path.read_text().replace("Dana  Levi", "Dana Levi"))
    with pytest.raises(ProfileChangedError):
        save_profile(path, load_profile(path), expected=seen)


def test_a_trailing_slash_on_a_non_url_is_kept(tmp_path: Path) -> None:
    """Catches undoing every string equal to old + "/": a stack item the user
    changed from "CI" to "CI/" would be silently reverted."""
    path = copy_example_profile(tmp_path)
    raw = json.loads(path.read_text())
    raw["stack"][0] = "CI"
    path.write_text(json.dumps(raw))
    edited = load_profile(path).model_copy(update={"stack": ("CI/", "React")})
    save_profile(path, edited, expected=fingerprint(path))
    assert json.loads(path.read_text())["stack"] == ["CI/", "React"]


def test_a_deleted_file_is_a_conflict_not_a_crash(tmp_path: Path) -> None:
    """Catches a bare FileNotFoundError reaching the screen when the file is
    removed while it is open."""
    path = copy_example_profile(tmp_path)
    profile = load_profile(path)
    seen = fingerprint(path)
    path.unlink()
    with pytest.raises(ProfileChangedError):
        save_profile(path, profile, expected=seen)


def test_an_unchanged_save_is_byte_identical(tmp_path: Path) -> None:
    """Catches a save that reorders keys to model order: saving without an
    edit would rewrite the file and show as a diff in the owner's editor."""
    path = copy_example_profile(tmp_path)
    save_profile(path, load_profile(path), expected=fingerprint(path))
    assert path.read_bytes() == EXAMPLE.read_bytes()


def test_a_new_key_goes_after_the_existing_ones(tmp_path: Path) -> None:
    """Catches new keys inserted in model order among old ones, or lost: the
    old layout must stay put and the new key must appear."""
    path = copy_example_profile(tmp_path)
    profile = load_profile(path).model_copy(update={"location": ""})
    save_profile(path, profile, expected=fingerprint(path))
    keys = list(json.loads(path.read_text()))
    assert "location" not in keys
    again = load_profile(path).model_copy(update={"location": "Haifa"})
    save_profile(path, again, expected=fingerprint(path))
    assert list(json.loads(path.read_text()))[-1] == "location"


def test_an_unknown_key_keeps_its_position(tmp_path: Path) -> None:
    """Catches moving unknown keys to the end (or the front) on save: a note
    the owner placed between two facts would jump, and the file would diff."""
    path = copy_example_profile(tmp_path)
    raw = json.loads(path.read_text())
    items = list(raw.items())
    items.insert(3, ("notes", "keep me here"))
    path.write_text(json.dumps(dict(items), indent=2, ensure_ascii=False) + "\n")
    before = list(json.loads(path.read_text()))
    save_profile(path, load_profile(path), expected=fingerprint(path))
    assert list(json.loads(path.read_text())) == before
    assert before[3] == "notes"


def test_a_save_keeps_the_files_permission_bits(tmp_path: Path) -> None:
    """Catches an atomic replace that gives the new file the default umask: a
    profile.json the owner made private (0600) would come back readable by others."""
    path = copy_example_profile(tmp_path)
    path.chmod(0o600)
    save_profile(path, load_profile(path), expected=fingerprint(path))

    assert path.stat().st_mode & 0o777 == 0o600
