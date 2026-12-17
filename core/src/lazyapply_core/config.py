"""Settings and tuned constants.

Everything the system treats as a knob lives here, not in a prompt string. The
verdict thresholds especially: a number inside a prompt cannot be unit-tested,
cannot be swept against the golden set, and cannot be explained to a user.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from lazyapply_core.home import env_file, home_dir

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
"""How many projects a CV carries where the profile has them.

A posting that matched one project (or none) still shows two: even a project
the posting never asked about says what its owner builds, and a CV with no
project reads as a candidate with nothing built outside work."""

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


class Thresholds(BaseModel):
    """Verdict boundaries. See ``evaluate.verdict`` for how they combine."""

    skip_below: float = Field(default=0.60, ge=0.0, le=1.0)
    """must_have_coverage under this -> SKIP."""

    generate_at: float = Field(default=0.80, ge=0.0, le=1.0)
    """must_have_coverage at or above this (and score >= min_score) -> GENERATE."""

    min_score: int = Field(default=70, ge=0, le=100)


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
    # so it gets the expensive model. Judgment runs on every check.
    extraction_model: str = "claude-opus-5"
    judgment_model: str = "claude-haiku-4-5"
    embedding_model: str = "voyage-3-lite"

    composition_model: str = "claude-haiku-4-5"
    """Writes the CV's bullets and summary. Arrives in the next slice.

    It exists already because ``compose.keys.plan_key`` folds a model id into
    a key that identifies *composed bullets*, and the only model setting on
    hand was ``judgment_model`` -- the fit evaluator's. Threading that one
    read correctly today purely because the two values coincide, while meaning
    something false: changing the evaluator's model would have invalidated
    every stored CV, and changing the composer's would not have invalidated
    any. Same default, so no key changes when this lands.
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

    collection_version: str = "evidence_v2"
    """Physical collection the alias points at. Changing chunking or embedding
    model means building a new one alongside, then repointing the alias
    atomically. v2 because the payload gained ``profile_id`` and the point id now
    derives from it, so v1 points cannot be read or replaced by a scoped store."""

    vector_size: int = 512
    """voyage-3-lite output dimensions."""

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
    contact details."""

    jobs_dir: Path = Field(default_factory=lambda: home_dir() / "jobs")
    """The TUI's queue: one folder per pasted posting. Beside ``out/`` and
    private for the same reason -- a posting pasted for a real application is
    the owner's business."""

    thresholds: Thresholds = Thresholds()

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


def load_settings(data_dir: Path | None = None, cache_dir: Path | None = None) -> Settings:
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
    """
    overrides = {
        key: value
        for key, value in (("data_dir", data_dir), ("cache_dir", cache_dir))
        if value is not None
    }
    # pydantic-settings accepts _env_file at runtime only, so the type does not know it.
    settings = Settings(_env_file=env_file())  # type: ignore[call-arg]

    return settings.model_copy(update=overrides) if overrides else settings
