"""``settings.json``: the values changed on the settings screen, and nothing else.

A file of its own rather than lines in ``.env``. That one holds the key and the
user's comments, and a bug in rewriting it could lose both, so no command ever
writes it. JSON rather than TOML, because Python reads TOML and cannot write it.

This module knows the file and which names it may hold. What a value may be is
``config.py``'s: the ranges live on the fields there, so the file, ``.env`` and
the environment are held to the same ones.

A name that is not offered is an error, not something to skip. It is either a
typing mistake, which would otherwise look like a setting that does not work,
or an API key pasted into the wrong file. So no message here repeats a value.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, NoReturn

from lazyapply_core.atomic import write_text_atomic
from lazyapply_core.home import prepare_private, settings_file, shown

OFFERED = (
    "out_dir",
    "default_mode",
    "max_years_back",
    "max_positions",
    "min_projects",
    "max_revisions",
    "extraction_model",
    "judgment_model",
    "composition_model",
    "polish_model",
    "thresholds.generate_at",
    "thresholds.min_score",
    "thresholds.skip_below",
)
"""The settings a user may save, in the order the screen lists them. A dot
means one value inside another: each threshold is changed on its own."""


class SettingsFileError(ValueError):
    """The file cannot be used as it is. The message is for the user."""


def read_saved() -> dict[str, Any]:
    """What the file holds, with its names checked and its values not.

    Raises:
        SettingsFileError: if it cannot be read, is not a JSON object, or
            holds a name that is not offered.
    """
    path = settings_file()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"), parse_constant=_refuse_constant)
    except (FileNotFoundError, NotADirectoryError):
        # The second is a home that is a file, which is reported as that elsewhere.
        return {}
    except OSError as exc:
        raise _broken("cannot be read") from exc
    except ValueError as exc:
        raise _broken("is not valid JSON") from exc

    if not isinstance(saved, dict):
        raise _broken("does not hold settings")
    _check_names(saved)

    return saved


def write_saved(values: Mapping[str, Any]) -> None:
    """Replace the file with ``values``, in one step.

    Raises:
        HomeError: if the home cannot be written to.
        OSError: if the file cannot. The old one is then unchanged.
    """
    path = settings_file()
    text = json.dumps(values, indent=2, ensure_ascii=False)

    prepare_private(path)
    write_text_atomic(path, f"{text}\n")


def _check_names(saved: Mapping[str, Any]) -> None:
    groups = {name.partition(".")[0] for name in OFFERED if "." in name}
    for name, value in saved.items():
        if name not in groups:
            _check_offered(name)
        elif isinstance(value, dict):
            for inner in value:
                _check_offered(f"{name}.{inner}")
        else:
            raise _broken(f"needs a group of values for {name}")


def _check_offered(name: str) -> None:
    if name not in OFFERED:
        raise _broken(f"has no setting called {name}")


def _refuse_constant(_: str) -> NoReturn:
    """``NaN`` and the infinities, which Python reads and JSON does not have."""
    raise ValueError("not a JSON number")


def _broken(problem: str) -> SettingsFileError:
    return SettingsFileError(f"{shown(settings_file())} {problem}; fix or delete the file")
