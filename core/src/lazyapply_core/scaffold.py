"""The files ``init`` creates: a profile, the sample, the guide and ``.env``.

One rule governs all of it: **nothing that exists is ever written to.** The
home holds a key, hand-written evidence and facts corrected over months, and
``init`` is meant to be run again whenever something is missing. So each file is
looked at on its own, and there is no "force".

A folder is built under a hidden name beside its place and renamed into it. It
therefore exists whole or not at all: a half-copied profile would look complete
to the next run, which leaves alone whatever exists, and every check after that
would be made against part of the evidence.

The sample is a profile like any other, so the tool can be tried before any
evidence is written. It keeps its own name and folder, and the guide sits
outside ``evidence/``, because every ``.md`` file in there is read as fact.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from lazyapply_core.config import REPO_ROOT
from lazyapply_core.domain import Profile
from lazyapply_core.home import (
    HomeError,
    default_profile,
    env_file,
    home_dir,
    prepare_private,
    profile_names,
    profiles_dir,
    set_default_profile,
    shown,
)

SAMPLE_PROFILE = "dana-levi"
"""The fictional profile. Its folder carries its ``profile_id``, as any must."""

_SAMPLE_PARTS = ("profile.json", "evidence", "roles")
"""What of the sample is a profile. The rest of ``data/example`` is a cache of
real extractions for the evals, and belongs in no one's home."""

_PACKAGE = Path(__file__).parent

_PRIVATE_FILE_MODE = 0o600
"""Owner only, for the file that holds the key."""

_PLAIN_FILE_MODE = 0o644
"""The guide holds nothing private, and the home around it is closed anyway."""

_ENV_TEXT = """\
# Searching your evidence needs a Voyage AI key. Get one at
# https://dashboard.voyageai.com and paste it after the equals sign.
VOYAGE_API_KEY=

# Claude is called through Claude Code, on your own subscription. To pay for the
# Anthropic API instead, uncomment both lines and add a key.
# MODEL_BACKEND=api
# ANTHROPIC_API_KEY=
"""


def sample_dir() -> Path:
    """Where the sample is read from: the installed package, or the clone."""
    installed = _PACKAGE / "example"

    return installed if installed.is_dir() else REPO_ROOT / "data/example"


def guide_text() -> str:
    """What ``EVIDENCE.md`` says."""
    return (_PACKAGE / "evidence_guide.md").read_text(encoding="utf-8")


def own_profiles() -> tuple[str, ...]:
    """Every profile that is not the sample."""
    return tuple(name for name in profile_names() if name != SAMPLE_PROFILE)


def create_missing(profile: Profile | None) -> tuple[Path, ...]:
    """Create what the home lacks, and ``profile`` if its folder is not there.

    Returns what was created, in the order a person would want to read it. The
    first profile of the user's own becomes the default.

    Raises:
        HomeError: if something cannot be created. What was created before it
            is whole and stays, and running again does the rest.
    """
    prepare_private(home_dir())
    created: list[Path] = []

    if profile is not None and _create_folder(
        profile.profile_id, lambda folder: _fill_profile(folder, profile)
    ):
        created.append(profiles_dir() / profile.profile_id / "profile.json")
    if _create_folder(SAMPLE_PROFILE, _fill_sample):
        created.append(profiles_dir() / SAMPLE_PROFILE)

    guide = home_dir() / "EVIDENCE.md"
    if _create_file(guide, guide_text(), mode=_PLAIN_FILE_MODE):
        created.append(guide)
    if _create_file(env_file(), _ENV_TEXT, mode=_PRIVATE_FILE_MODE):
        created.append(env_file())

    own = own_profiles()
    if default_profile() is None and len(own) == 1:
        set_default_profile(own[0])

    return tuple(created)


def _fill_profile(folder: Path, profile: Profile) -> None:
    (folder / "evidence").mkdir()
    facts = profile.model_dump_json(indent=2, exclude_defaults=True)
    (folder / "profile.json").write_text(f"{facts}\n", encoding="utf-8")


def _fill_sample(folder: Path) -> None:
    """Copies contents and not modes: an installed file may be read-only, and
    the sample is there to be edited."""
    for part in _SAMPLE_PARTS:
        source = sample_dir() / part
        if source.is_dir():
            shutil.copytree(source, folder / part, copy_function=shutil.copyfile)
        else:
            shutil.copyfile(source, folder / part)


def _create_folder(name: str, fill: Callable[[Path], None]) -> bool:
    """Make ``profiles/<name>`` whole, or leave one that exists alone."""
    target = profiles_dir() / name
    if target.exists():
        return False

    scratch = target.with_name(f".{name}.tmp")
    with _reported(target):
        shutil.rmtree(scratch, ignore_errors=True)
        try:
            scratch.mkdir(parents=True)
            fill(scratch)
            os.replace(scratch, target)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    return True


def _create_file(path: Path, text: str, *, mode: int) -> bool:
    """Write a new file with ``mode`` from the start, or leave one that exists.

    The system refuses an existing name, so there is no moment between looking
    and writing, and a key file is never readable by others even briefly. One
    cut off halfway is removed, or the next run would take it for whole.
    """
    with _reported(path):
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
        except FileExistsError:
            return False
        try:
            with open(descriptor, "w", encoding="utf-8") as file:
                file.write(text)
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    return True


@contextmanager
def _reported(target: Path) -> Iterator[None]:
    """Turn a full disk or a read-only folder into one sentence."""
    try:
        yield
    except OSError as exc:
        reason = exc.strerror or str(exc)
        raise HomeError(f"cannot create {shown(target)}: {reason}") from exc
