"""Settings and tuned constants.

Everything the system treats as a knob lives here, not in a prompt string. The
verdict thresholds especially: a number inside a prompt cannot be unit-tested,
cannot be swept against the golden set, and cannot be explained to a user.

A value can come from five places, and the first that has it wins: a command
option, an environment variable, ``settings.json``, ``.env``, the default here.
The file is above ``.env`` so that a change made on the settings screen takes
effect even where an older value was once written by hand. Ranges live on the
fields, so every one of those places is held to the same ones.

A value that is refused is reported as ``BadSettings``, in one sentence that
names the setting and where it came from and never the value, which may be a
key pasted into the wrong line.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import (
    BaseSettings,
    DotEnvSettingsSource,
    EnvSettingsSource,
    InitSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    SettingsError,
)

from lazyapply_core.domain import Mode
from lazyapply_core.home import env_file, home_dir, settings_file, shown
from lazyapply_core.models import accepted
from lazyapply_core.settings_file import SettingsFileError, read_saved

REPO_ROOT = Path(__file__).resolve().parents[3]
"""The clone this code runs from. Only for what exists in a clone alone: the
golden set, the sample in ``data/example``, and the tests. Installed, it points
inside uv's tool folder, so nothing the user owns may hang off it."""

DEFAULT_MAX_RETRIES = 5
"""Default for ``Settings.max_retries``, and for a client built without
settings in hand.

Defined here rather than four times over, because every provider module needs
the same fallback and a knob with four definitions is four knobs.
"""

DEFAULT_REQUEST_TIMEOUT_S = 60.0
"""Default for ``Settings.request_timeout_s``. See it for the reasoning."""

MIN_PROJECTS = 2
"""Default for ``Settings.min_projects``: how many projects a CV carries where the profile has them.

A posting that matched one project (or none) still shows two: even a project
the posting never asked about says what its owner builds, and a CV with no
project reads as a candidate with nothing built outside work."""

MIN_PROJECTS_CEILING = 3
"""The highest ``min_projects`` accepted.

Measured with long bullets and eight spare projects, on a posting that matches
well and one that does not. At 3 a seven-job CV still fits, after up to three
trims. At 4 it can need all five and shows two projects anyway, and at 5 it
runs to two pages, so no CV is made at all."""

MAX_ADDED_PROJECTS = 4
"""The most projects the room fill adds beyond what the plan already carries.

A ceiling on composer calls, not on the page: each added project is one call
and only the render says whether the page has room, so a roomy page stops here
rather than at the end of the ranking. Four, so a CV that matched one project
and was floored to two can reach six -- more than that is a portfolio, not a
CV."""

MAX_LINK_PROJECTS = 6
"""The most projects named on the link line.

Measured on the example profile: a project with one link prints as just its
name, and one with two adds ``(App)``; with that mix the one-line budget holds
about six. So six is a ceiling on the work done, not what keeps the line to
one row -- ``compose.link_line`` drops from the tail until a real line fits."""

MAX_POSITIONS = 7
"""The most employment positions a CV carries.

The largest count ``compose.quota`` measured fitting one page, at one bullet
each. Past it nothing in the pipeline keeps the page to one.
"""

MAX_REVISIONS_PER_CV = 20
"""The most revisions one stored CV accepts, abandoned branches included.

Twenty is a ceiling on the work and the disk, not a judgement about taste: a
revision is one model call, one render and a directory of four files, and a CV
steered twenty times is one the user should regenerate. Counted over every
version of a ``plan_key`` rather than from the current one, so undoing and
revising again is not a way round it. Undo does not count: a cap that locks a
user out of going back is worse than none.
"""

MAX_YEARS_BACK = 15
"""A job that ended longer ago than this is left off.

Fifteen years is where a job stops showing anything the newer ones do not:
the career is continuous without it, and what it says about current ability is
said better by recent work. The summary's declared years are unaffected.
"""


MAX_POLISH_QUESTIONS = 3
"""The most questions one polish asks.

For the whole polish, not for each draft: they come once, with the first. Each is a box to
fill before a redraft. Three covers what a story usually lacks (your part,
the hard bit, the result) and still fits on the screen with the draft; more reads as a form to
start over."""


class CvLimits(BaseModel):
    """How much of a career one CV carries, and how often it may be revised.

    One object, so ``plan``, ``cv`` and a revision are handed the same four
    numbers: passed apart, a caller could forget one and compute a different
    key for the same posting. Ranges are on ``Settings``, which is where a
    value from outside arrives.
    """

    model_config = ConfigDict(frozen=True)

    max_years_back: int = MAX_YEARS_BACK
    max_positions: int = MAX_POSITIONS
    min_projects: int = MIN_PROJECTS
    max_revisions: int = MAX_REVISIONS_PER_CV


SHIPPED_LIMITS = CvLimits()
"""The limits with nothing changed: what the CV evals measure, and what
``compose_cv`` uses for a caller with no settings."""


COVERAGE_ORDER = "generate_at must not be below skip_below"
"""The refusal for a pair of thresholds that disagree. A constant, so the
settings screen can recognise it and say it with the labels it shows."""


def absolute_folder(folder: str | Path) -> Path:
    """``folder`` with ``~`` expanded.

    Raises:
        ValueError: if it is not a full path, so it would depend on where a
            command was started.
    """
    expanded = Path(os.path.expanduser(folder))
    if not str(folder).strip() or not expanded.is_absolute():
        raise ValueError("must be a full path, or start with ~/")

    return expanded


class Thresholds(BaseModel):
    """Verdict boundaries. See ``evaluate.verdict`` for how they combine."""

    skip_below: float = Field(default=0.60, ge=0.0, le=1.0)
    """must_have_coverage under this -> SKIP."""

    generate_at: float = Field(default=0.80, ge=0.0, le=1.0)
    """must_have_coverage at or above this (and score >= min_score) -> GENERATE."""

    min_score: int = Field(default=70, ge=0, le=100)

    @model_validator(mode="after")
    def _generate_is_not_below_skip(self) -> Self:
        """Below ``skip_below`` the verdict is SKIP already, so a lower
        ``generate_at`` would be accepted and change nothing."""
        if self.generate_at < self.skip_below:
            raise ValueError(COVERAGE_ORDER)

        return self


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file_encoding="utf-8", extra="ignore")
    """No ``env_file`` here: it would be fixed at import, before anything could
    move the home folder. ``load_settings`` names it on each call."""

    model_backend: Literal["claude-code", "api"] = "claude-code"
    """Who answers model calls: ``claude -p`` on the user's Claude Code
    subscription, or the Anthropic API with ``anthropic_api_key``.

    Claude Code by default, because the person running this tool -- the owner
    daily, or anyone who clones it -- already has Claude Code and is not paying
    per token for it. The API stays one setting away. ``--fake`` overrides
    both; cache keys name the model, not the backend, so either reuses what
    the other stored.
    """

    anthropic_api_key: str = ""
    """Read only when ``model_backend`` is ``api``."""
    voyage_api_key: str = ""

    qdrant_url: str = ""
    """A Qdrant server to search. Empty means search in memory.

    In memory by default, because a profile is a few dozen blocks: filling a
    store from the embedding cache at start costs no request, needs no Docker,
    and cannot search evidence as it was before the last edit.
    """

    # --- Models -------------------------------------------------------------
    # Split by leverage: extraction runs once per role and is cached forever,
    # so it gets the strongest model. Judgment and writing run far more often and
    # had the lightest one, until a comparison found both Haikus failing at least a
    # third of the time there, and Sonnet never.
    # Each Claude setting is a word or an exact name; ``models.resolve`` gives
    # the name to send.
    extraction_model: str = "opus"
    judgment_model: str = "sonnet"
    embedding_model: str = "voyage-4-lite"

    composition_model: str = "sonnet"
    """Writes the CV's bullets and summary, and makes the changes asked for on
    Review, so a CV keeps one voice.

    Apart from ``judgment_model``, though the defaults are the same:
    ``compose.keys.plan_key`` folds this one into a key that identifies
    *composed bullets*. With one setting for both, changing the evaluator's
    model would invalidate every stored CV.
    """

    polish_model: str = "opus"
    """Turns the owner's notes about one story into its paragraph.

    The strongest one: it runs a few times per story, and every later verdict and bullet stands
    on the result.
    """

    # --- Provider behaviour -------------------------------------------------
    max_retries: int = DEFAULT_MAX_RETRIES
    """Retries per request, passed to every provider client.

    The Anthropic SDK's own default is 2. That is a reasonable number and not
    the point: inheriting it silently means a rate-limited run and a slow run
    look identical in the cost report, and nothing in this repo stated what
    the policy was. ``telemetry.report`` already notes one rate-limited retry
    skewing median latency, which is that gap having cost something.

    The SDKs keep owning the backoff. Both do exponential backoff with jitter
    and honour ``Retry-After``; reimplementing that here would be more code
    doing the same job slightly worse.
    """

    request_timeout_s: float = DEFAULT_REQUEST_TIMEOUT_S
    """Per-request timeout, in seconds.

    One composition call writes at most ``MAX_OUTPUT_TOKENS`` of prose, so a
    minute is generous. Without a value here a hung connection hangs the
    command with nothing to interrupt it.
    """

    # --- Vector store -------------------------------------------------------
    collection_alias: str = "evidence"
    """Stable name the app always queries."""

    collection_version: str = "evidence_v3"
    """Physical collection the alias points at. Changing chunking or embedding
    model means building a new one alongside, then repointing the alias
    atomically. v2 because the payload gained ``profile_id`` and the point id now
    derives from it, so v1 points cannot be read or replaced by a scoped store.
    v3 because voyage-4-lite returns 1024 numbers, and a collection's vector size
    is fixed when it is created."""

    vector_size: int = 1024
    """voyage-4-lite output dimensions, its default."""

    # --- Retrieval ----------------------------------------------------------
    top_k: int = 3
    """Candidates retrieved per requirement. No score threshold yet — scores
    are collected against the golden set first, then a threshold is chosen
    from that data rather than from intuition."""

    # --- Paths --------------------------------------------------------------
    data_dir: Path = Field(default_factory=lambda: home_dir() / "profiles")
    """One profile's folder: ``profile.json``, ``evidence/`` and ``roles/``.

    The default is the folder that holds all of them, which is no profile at
    all: none is chosen until the command line does it."""

    cache_dir: Path = Field(default_factory=lambda: home_dir() / ".cache")

    out_dir: Path = Field(default_factory=lambda: home_dir() / "out")
    """Where each application's folder goes. In the home folder, not the
    working directory, so the command can run from anywhere and the CVs still
    land in one place -- and the one place is private, because they carry real
    contact details. A user may move it, and then its privacy is theirs."""

    jobs_dir: Path = Field(default_factory=lambda: home_dir() / "jobs")
    """The TUI's queue: one folder per pasted posting. Beside ``out/`` and
    private for the same reason -- a posting pasted for a real application is
    the owner's business."""

    # --- What a user tunes ----------------------------------------------------
    default_mode: Mode = Mode.DEEP
    """How the TUI's paste box opens. Deep, because a CV nobody looked at should
    be something the user asked for."""

    max_years_back: int = Field(default=MAX_YEARS_BACK, ge=1, le=50)
    max_positions: int = Field(default=MAX_POSITIONS, ge=1, le=MAX_POSITIONS)
    min_projects: int = Field(default=MIN_PROJECTS, ge=0, le=MIN_PROJECTS_CEILING)
    max_revisions: int = Field(default=MAX_REVISIONS_PER_CV, ge=1, le=100)

    thresholds: Thresholds = Thresholds()

    @field_validator("anthropic_api_key", "voyage_api_key")
    @classmethod
    def _key_without_its_edges(cls, key: str) -> str:
        """A key pasted with a line break is refused as a header by the HTTP library, in a
        sentence that quotes it."""
        return key.strip()

    @field_validator("extraction_model", "judgment_model", "composition_model", "polish_model")
    @classmethod
    def _model_is_claude(cls, model: str) -> str:
        """Here, so that every place a value can come from is held to it."""
        return accepted(model)

    @field_validator("out_dir")
    @classmethod
    def _out_dir_is_absolute(cls, folder: Path) -> Path:
        """Expand ``~``, and refuse a path that depends on where a command was
        started. The disk is not looked at: an unplugged drive is no reason to
        stop a command that writes no CV."""
        return absolute_folder(folder)

    @property
    def limits(self) -> CvLimits:
        """The four numbers the composer and the revisions are held to."""
        return CvLimits(
            max_years_back=self.max_years_back,
            max_positions=self.max_positions,
            min_projects=self.min_projects,
            max_revisions=self.max_revisions,
        )

    @property
    def roles_cache(self) -> Path:
        """Cached requirement extractions. Three commands read this and all
        three must agree, or one silently pays Opus again."""
        return self.cache_dir / "roles"

    @property
    def judgments_cache(self) -> Path:
        """Fit judgments, keyed by the model and the exact prompt sent."""
        return self.cache_dir / "judgments"

    @property
    def bullets_cache(self) -> Path:
        """Composed bullets, keyed by ``position_key``. One file per position
        per (evidence, requirements, model, prompt) combination."""
        return self.cache_dir / "bullets"

    @property
    def project_ranks_cache(self) -> Path:
        """Which order the profile's projects were ranked in for each posting."""
        return self.cache_dir / "project-ranks"

    @property
    def titles_cache(self) -> Path:
        """Which declared title was picked for each posting."""
        return self.cache_dir / "titles"

    @property
    def revisions_cache(self) -> Path:
        """Revised bullets and summaries, keyed by what the model was shown."""
        return self.cache_dir / "revisions"

    @property
    def cvs_cache(self) -> Path:
        """Finished CVs, keyed by ``plan_key``. One directory each, holding
        the PDF, the HTML it was rendered from, and a manifest saying why."""
        return self.cache_dir / "cvs"

    @property
    def usage_log(self) -> Path:
        """Append-only JSONL of every provider call. Lives beside the caches
        because it is derived data: deleting it loses history, nothing else."""
        return self.cache_dir / "usage.jsonl"

    @property
    def evidence_dir(self) -> Path:
        return self.data_dir / "evidence"

    @property
    def profile_path(self) -> Path:
        return self.data_dir / "profile.json"

    @property
    def roles_dir(self) -> Path:
        return self.data_dir / "roles"


class BadSettings(ValueError):
    """A setting is not usable. One sentence for the user, without the value."""


class Source(StrEnum):
    """Where a value in force came from, highest first."""

    ENVIRONMENT = "environment"
    SAVED = "saved"
    ENV_FILE = "env_file"
    DEFAULT = "default"


def load_settings(
    data_dir: Path | None = None,
    cache_dir: Path | None = None,
    *,
    saved: Mapping[str, Any] | None = None,
) -> Settings:
    """Build settings, optionally relocating the data and cache directories.

    The overrides exist so the README quickstart can run against
    ``data/example/`` without editing a config file, and so a test can point
    every derived artefact somewhere disposable.

    They are applied here rather than threaded alongside ``settings`` through
    each command, so that ``settings.cache_dir`` is the single answer to
    "where does derived data go". It was not, once: the usage log resolved
    from the unmodified settings while every other cached artefact honoured
    ``--cache-dir``, and a run pointed at a temporary directory still appended
    to the real log.

    ``saved`` is used in place of ``settings.json``, so ``{}`` means without it.

    Raises:
        BadSettings: whatever is wrong, and wherever it is.
    """
    overrides = {
        key: value
        for key, value in (("data_dir", data_dir), ("cache_dir", cache_dir))
        if value is not None
    }
    try:
        values = dict(read_saved() if saved is None else saved)
    except SettingsFileError as exc:
        raise BadSettings(str(exc)) from exc
    settings = _layered(values)

    return settings.model_copy(update=overrides) if overrides else settings


def source_of(name: str, saved: Mapping[str, Any]) -> Source:
    """The highest place that sets ``name``, such as ``thresholds.min_score``.

    ``saved`` is what ``settings.json`` holds.
    """
    layers: tuple[tuple[Source, Mapping[str, Any]], ...] = (
        (Source.ENVIRONMENT, EnvSettingsSource(Settings)()),
        (Source.SAVED, saved),
        (Source.ENV_FILE, DotEnvSettingsSource(Settings, env_file=env_file())()),
    )

    return next((source for source, values in layers if _holds(values, name)), Source.DEFAULT)


def _layered(saved: dict[str, Any]) -> Settings:
    """``Settings`` with ``saved`` between the environment and ``.env``.

    A class made per call, because a source is handed the class and nothing
    else: this is the only way to give it a value that differs between calls.
    """

    class Layered(Settings):
        @classmethod
        def settings_customise_sources(
            cls,
            settings_cls: type[BaseSettings],
            init_settings: PydanticBaseSettingsSource,
            env_settings: PydanticBaseSettingsSource,
            dotenv_settings: PydanticBaseSettingsSource,
            file_secret_settings: PydanticBaseSettingsSource,
        ) -> tuple[PydanticBaseSettingsSource, ...]:
            saved_settings = InitSettingsSource(settings_cls, init_kwargs=saved)

            return init_settings, env_settings, saved_settings, dotenv_settings

    try:
        # pydantic-settings accepts _env_file at runtime only, so the type does not know it.
        return Layered(_env_file=env_file())  # type: ignore[call-arg]
    except ValidationError as exc:
        raise BadSettings(_refused(exc, saved)) from exc
    except SettingsError as exc:
        raise BadSettings(_not_json(exc)) from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise BadSettings(f"cannot read {shown(env_file())}") from exc


def _holds(values: Mapping[str, Any], name: str) -> bool:
    group, _, inner = name.partition(".")
    if not inner:
        return group in values
    held = values.get(group)

    return isinstance(held, Mapping) and inner in held


def _refused(exc: ValidationError, saved: Mapping[str, Any]) -> str:
    """The first problem, as one sentence. Never ``str(exc)``, which quotes the value."""
    error = exc.errors()[0]
    name = ".".join(str(part) for part in error["loc"])
    problem = error["msg"].removeprefix("Value error, ")
    # Thresholds that disagree are two values, and one may be a default nobody can check.
    names = (
        ("thresholds.generate_at", "thresholds.skip_below")
        if name == "thresholds" and error["type"] == "value_error"
        else (name,)
    )
    found = {source_of(each, saved) for each in names}
    highest = next(source for source in Source if source in found)

    return f"{name}: {problem} (check {_place(highest)})"


def _not_json(exc: SettingsError) -> str:
    """``SettingsError`` names the field and one of pydantic's own classes. The
    place is found by asking the first of the two sources again."""
    found = re.search(r'field "(\w+)"', str(exc))
    name = found.group(1) if found else "a setting"
    try:
        EnvSettingsSource(Settings)()
        place = _place(Source.ENV_FILE)
    except SettingsError:
        place = _place(Source.ENVIRONMENT)

    return f"{name}: must be valid JSON (check {place})"


def _place(source: Source) -> str:
    if source is Source.SAVED:
        return shown(settings_file())
    if source is Source.ENV_FILE:
        return shown(env_file())

    return "the environment"
