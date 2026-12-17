"""Profiles inside a home folder, copied from the committed example."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from lazyapply_core.config import REPO_ROOT

EXAMPLE = REPO_ROOT / "data/example"


def add_profile(home: Path, name: str, *, profile_id: str | None = None) -> Path:
    """The example as ``home/profiles/<name>``. ``profile_id`` defaults to ``name``."""
    folder = home / "profiles" / name
    folder.mkdir(parents=True)
    for part in ("evidence", "roles"):
        shutil.copytree(EXAMPLE / part, folder / part)

    facts = json.loads((EXAMPLE / "profile.json").read_text())
    facts["profile_id"] = profile_id or name
    (folder / "profile.json").write_text(json.dumps(facts, indent=2))

    return folder
