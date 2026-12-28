"""Writing profile.json back, without losing anything the file holds.

The file is the only copy of the profile. The profile screen reads it once and
saves much later, and an editor (or the owner's own hand) may change it in
between. Saving blind would erase that change without a word, so the screen
keeps the file's ``fingerprint`` from when it read and ``save_profile`` refuses
when the file no longer matches. The cost is one extra reload after a
conflict; the alternative was a lost edit nobody knew about.

The model owns the values of the keys it knows. They come only from the
profile being saved, with defaults left out: a phone number cleared on screen
disappears from the file rather than being kept from the old text. The file
keeps its own key order, so an unchanged save is byte-identical; a key new to
the file goes last. The raw file contributes only keys the model does not know
(a hand-written ``notes``), which stay where they were. A save that rebuilt the file
from the model alone would delete them, and the user never agreed to that. A known
key holding its default in the file (``"phone": ""``) is dropped on save, so such a
file's first save is not byte-identical.

If the current file cannot be read as a JSON object there is nothing to
preserve, so the save writes the model's keys alone. The fingerprint check
comes first, and the screen cannot have opened a file it could not load.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from lazyapply_core.atomic import write_text_atomic
from lazyapply_core.domain import Profile

CHANGED_MESSAGE = "profile.json changed since it was opened; reload to see it"
"""What the user is told when the file moved under the screen."""


class ProfileChangedError(Exception):
    """The file on disk is not the one the caller read, or is gone."""

    def __init__(self) -> None:
        super().__init__(CHANGED_MESSAGE)


def fingerprint(path: Path) -> str:
    """A hash of the file's current bytes, so any outside edit changes it."""
    return fingerprint_bytes(path.read_bytes())


def save_profile(path: Path, profile: Profile, *, expected: str) -> str:
    """Write ``profile`` to ``path`` and return the fingerprint of what was written.

    Raises:
        ProfileChangedError: if the file's fingerprint is not ``expected``, or
            the file is gone. Nothing is written.
    """
    try:
        current = path.read_bytes()
        mode = path.stat().st_mode & 0o777
    except FileNotFoundError:
        raise ProfileChangedError from None
    if fingerprint_bytes(current) != expected:
        raise ProfileChangedError
    text = profile_text(current, profile)
    write_text_atomic(path, text)
    path.chmod(mode)  # the replace gave the new file the default umask, not the old file's bits
    return fingerprint_bytes(text.encode("utf-8"))


def profile_text(current: bytes, profile: Profile) -> str:
    """What the file should say after saving ``profile`` over ``current`` (its bytes now).

    The merge ``save_profile`` writes, apart from writing: a save that must land together
    with other files (``stories.sync``) builds the text here and writes it as part of the group.
    """
    merged = _merge(profile, _parse_object(current))

    return json.dumps(merged, indent=2, ensure_ascii=False) + "\n"


def fingerprint_bytes(data: bytes) -> str:
    """The fingerprint of some bytes; the story files use the same one."""
    return hashlib.sha256(data).hexdigest()[:16]


def _parse_object(data: bytes) -> dict[str, Any]:
    """The bytes as a JSON object, or empty when they are not one."""
    try:
        raw = json.loads(data.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _merge(profile: Profile, raw: dict[str, Any]) -> dict[str, Any]:
    """Model values, in the old file's key order.

    A key the file already had keeps its place (unknown keys keep their old
    value), a model key new to the file goes after them in model order, and a
    known key the model no longer dumps is dropped.
    """
    dumped = _keep_spelling(profile.model_dump(mode="json", exclude_defaults=True), raw)
    known = set(type(profile).model_fields)
    merged: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in known:
            merged[key] = value
        elif key in dumped:
            merged[key] = dumped[key]
    for key, value in dumped.items():
        merged.setdefault(key, value)
    return merged


def _keep_spelling(dumped: Any, old: Any, key: str = "") -> Any:
    """Undo the one rewrite validation makes: a bare-host URL gains a ``/``.

    Without this, saving an untouched profile would change every link in it.
    Only a ``url`` value that differs by that slash at the same place in the
    file is restored, so a URL the user did edit is written as typed and a
    title or stack item ending in ``/`` is never touched.
    """
    if isinstance(dumped, dict) and isinstance(old, dict):
        return {
            child_key: _keep_spelling(value, old.get(child_key), child_key)
            for child_key, value in dumped.items()
        }
    if isinstance(dumped, list) and isinstance(old, list):
        return [
            _keep_spelling(value, old[i] if i < len(old) else None, key)
            for i, value in enumerate(dumped)
        ]
    if key == "url" and isinstance(dumped, str) and dumped == f"{old}/":
        return old
    return dumped
