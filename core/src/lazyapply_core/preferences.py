"""Change one setting, so that a change is either saved and in force, or neither.

The settings screen could write the file itself. It would then have to know
what makes a value acceptable, and that is not one rule: a range on the field,
a pair of thresholds that must agree, a folder on the disk. So the file is
reread, one value in it is altered, and the whole result is loaded the way
every command loads it. Only what loads is written, which means the screen
cannot save a file that stops the next command.

The file is reread rather than remembered because it may have changed since:
another window may have saved something, or the user may have broken it by
hand. A broken file is refused and left as it is, never replaced, because the
other settings in it are still worth fixing.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from lazyapply_core.config import BadSettings, Settings, Source, load_settings, source_of
from lazyapply_core.home import require_writable
from lazyapply_core.settings_file import OFFERED, SettingsFileError, read_saved, write_saved


def value_of(settings: Settings, name: str) -> object:
    """The value in force for ``name``, such as ``thresholds.min_score``."""
    value: object = settings
    for part in name.split("."):
        value = getattr(value, part)

    return value


def sources() -> dict[str, Source]:
    """Where each offered setting comes from now.

    Raises:
        BadSettings: if ``settings.json`` or ``.env`` cannot be used.
    """
    saved = _saved()
    load_settings(saved=saved)  # source_of reads the same layers and reports no problem in words

    return {name: source_of(name, saved) for name in OFFERED}


def change(name: str, value: object, *, current: Settings) -> Settings:
    """Save ``value`` for ``name`` and return the settings now in force.

    ``current`` gives the data and cache folders the app was started with.

    Raises:
        BadSettings: the value, or the file it would join, is not usable.
        HomeError: the output folder, or the home, cannot be written to.
        OSError: the file could not be written.
            After any of these the file is as it was.
    """
    saved = _saved()
    group, _, inner = name.partition(".")
    altered = saved | {group: {**saved.get(group, {}), inner: value} if inner else value}

    return _store(altered, name, current)


def reset(name: str, *, current: Settings) -> Settings:
    """Take ``name`` out of the file, so ``.env`` or the default is used again.

    Raises the same as ``change``: without this value, the ones that stay may
    no longer agree.
    """
    saved = _saved()
    altered = _without(saved, name)
    if altered == saved:
        return load_settings(current.data_dir, current.cache_dir, saved=saved)

    return _store(altered, name, current)


def _store(values: Mapping[str, Any], name: str, current: Settings) -> Settings:
    settings = load_settings(current.data_dir, current.cache_dir, saved=values)
    if name == "out_dir":
        require_writable(settings.out_dir)
    write_saved(values)

    return settings


def _without(saved: Mapping[str, Any], name: str) -> dict[str, Any]:
    group, _, inner = name.partition(".")
    rest = {key: value for key, value in saved.items() if key != group}
    if not inner:
        return rest
    kept = {key: value for key, value in saved.get(group, {}).items() if key != inner}

    return rest | {group: kept} if kept else rest


def _saved() -> dict[str, Any]:
    try:
        return read_saved()
    except SettingsFileError as exc:
        raise BadSettings(str(exc)) from exc
