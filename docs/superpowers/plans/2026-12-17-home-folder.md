# Home folder, init and install Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Anyone with Claude Code installs Lazy Apply with one command, runs `lazyapply init`, and
works from `~/LazyApply` with several profiles, no clone and no Docker.

**Architecture:** A new `home.py` is the only module that knows where the home folder is and which
profile is chosen; `config.py` takes its path defaults from it, and `cli/_shared.settings_for` turns
`--profile` / `--data-dir` into settings. Search defaults to an in-memory store filled by one
function. `init` is three parts: checks, scaffolding, and a thin command that asks and prints.

**Tech Stack:** Python 3.12, typer, pydantic-settings, hatchling `force-include`, pytest. No new
dependency.

**Spec:** `docs/superpowers/specs/2026-12-17-home-folder-design.md`

**Branch:** `feat/home-folder` (exists, holds the spec).

## Global Constraints

- Commands run from `core/`. Before every commit:
  `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
- **Four gates, one per group of tasks below. At each: explain, show it running, wait for the owner.
  Commit only after approval**, staging file by file, never `git add -A`.
- Never read `.env`, `.env.*` or `.secrets`, in the repo or in a home. The owner edits `.env.example`.
- Never print or quote anything from `data/michael*`. Examples and tests use `data/example/` only.
- `init` never overwrites anything. No real data in the repo or in uv's tool folder.
- Every error in the spec's "Errors" list is one sentence and exit code 1, never a traceback.
- Every test docstring names the wrong implementation it catches. Module docstrings carry the design
  argument. One blank line before `return`. Files ≤ ~200 lines of logic. mypy strict over `src`.
- Exact values: home `~/LazyApply`, variable `LAZYAPPLY_HOME`, file `default-profile`, sample profile
  `dana-levi`, guide `EVIDENCE.md`, default profile name offered by `init`: `main`.

## Decided while planning — for the owner to confirm

1. **Fake extractions are no longer stored (Task 5, not in the spec).** A `--fake` run on an uncached
   posting writes the canned extraction to `.cache/roles/` under the posting's hash, and a later real
   run trusts it. `init` sends newcomers to `--fake` first, so this must go. Checked on 2026-12-17: 3
   of the 51 entries in the owner's cache are the canned one. Task 9 drops them from the copy.
2. **`init --profile NEW`** creates that profile even when others exist. Without `--profile`, `init`
   asks only when there is no profile of your own, as the spec says.
3. **Old `out/` folders are copied into `out/<profile>/`**, not `out/`, or `revise` would not find them.
4. **`QDRANT_URL` must not be in the copied `.env`**, or the owner keeps needing Docker. `DATA_DIR` has
   no effect any more: a profile is always chosen by the rules in the spec.

## Review Focus

1. **`init` on Apple Silicon** — the first WeasyPrint import relaunches the process. If that happens
   after the questions, they are lost or asked twice. The renderer check runs first. Task 7,
   `test_the_renderer_loads_before_the_first_question`.
2. **`init` interrupted halfway** (ctrl-C at a question, or a copy cut off) — nothing half-made that a
   second run takes for complete. Task 6, `test_a_cut_off_copy_is_not_taken_for_a_profile`; Task 7,
   `test_giving_up_at_a_question_creates_nothing`.
3. **`default-profile` names a folder that was renamed or deleted** — one sentence with the names that
   exist, never a silent switch to another profile. Task 2, `test_a_stale_default_stops_with_the_names`.
4. **`LAZYAPPLY_HOME` set but empty, or starting with `~`** — empty means the default, not the working
   directory; `~` is expanded. Task 1.
5. **A home first created by a `--data-dir` run, not by `init`** — still private (0700), and a later
   `--profile` run still says to run `init`. Tasks 1 and 2.

## File Map

```
core/src/lazyapply_core/
  home.py              NEW  where home is, profile names, the default, choosing one, creating it privately
  scaffold.py          NEW  the files init creates; where the sample is; never overwrites
  checks.py            NEW  the three checks init prints: claude, renderer, key
  evidence_guide.md    NEW  copied to EVIDENCE.md
  cli/init.py          NEW  questions, one scaffold call, printing
  config.py            path defaults from home.py; qdrant_url empty
  applications.py      output_dir(): the one answer to "where do CVs go"
  ingest/profile.py    require_matching_id()
  ingest/pipeline.py   open_store(): a store that is ready to search
  store/               clamp scores; build_store without the in_memory flag or the shared global
  retrieve/requirements.py   extract_role(store=...)
  domain/manifest.py   profile_id: str | None
  service/stored.py, revise.py, moves.py, deps.py    profile check; in_memory removed
  cli/_shared.py       ProfileName option, settings_for, run_for; InMemory removed
  cli/*.py             --profile added, --in-memory removed
  cli/profile.py       list, use
  tui/session.py, queue.py, review/screen.py          Session.out_dir; undo/redo get the profile
core/pyproject.toml    force-include data/example
core/tests/conftest.py the autouse home fixture
```

---

# Gate 1 — home folder, profiles and output paths

### Task 1: The home folder

**Files:**
- Create: `core/src/lazyapply_core/home.py`, `core/tests/test_home.py`
- Modify: `config.py`, `embed/voyage.py:134`, `llm/__init__.py:32`, `cli/_shared.py` (`run_for`),
  `core/tests/conftest.py`, `core/tests/test_application_naming.py:66`,
  `core/tests/test_cli_cache_dir.py`, `core/tests/test_provider_clients.py:76`

**Interfaces (produces, in `home.py`, which imports no sibling but `atomic`):**
- `class HomeError(ValueError)` — a `ValueError`, so `USER_ERRORS` already covers it.
- `home_dir() -> Path` — `LAZYAPPLY_HOME`, expanded and absolute; unset or blank means `~/LazyApply`.
  Read from the environment on every call. **Not a `Settings` field**: pydantic-settings would read a
  field called `home` from `$HOME`, and `.env` lives inside the folder it would name.
- `env_file() -> Path` — `home_dir() / ".env"`.
- `shown(path: Path) -> str` — the path with the user's home folder written as `~`.
- `prepare_private(path: Path) -> None` — call before writing under `path`. Outside `home_dir()` it
  does nothing. Creates a missing home with mode `0o700`. Raises
  `HomeError("cannot write to <shown home>")` if it cannot be created, is not a folder, or is not
  writable.

- [ ] **Step 1: Isolate the suite.** In `conftest.py`:

```python
@pytest.fixture(autouse=True)
def _own_home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A home that does not exist yet, so no test can reach the real one."""
    home = tmp_path_factory.mktemp("home") / "LazyApply"
    monkeypatch.setenv("LAZYAPPLY_HOME", str(home))
    monkeypatch.delenv("QDRANT_URL", raising=False)

    return home
```

- [ ] **Step 2: Write the failing tests** (`test_home.py`):
  - `test_home_defaults_to_lazyapply_in_the_users_home`: variable deleted → `Path.home() / "LazyApply"`.
  - `test_a_blank_variable_means_the_default`: `""` and `"  "` → the same.
  - `test_a_tilde_is_expanded`: `"~/elsewhere"` → `Path.home() / "elsewhere"`.
  - `test_every_default_path_hangs_off_home`: `load_settings()` gives `cache_dir == home/".cache"`,
    `jobs_dir == home/"jobs"`, `out_dir == home/"out"`. Replaces `test_out_dir_defaults_to_out_in_the_repo`.
  - `test_settings_read_the_env_file_in_home`: write `VOYAGE_API_KEY=from-home` to `home/.env`, delete
    the variable from the environment → `load_settings().voyage_api_key == "from-home"`.
  - `test_a_prepared_home_is_private`: after `prepare_private(home / "out")`,
    `stat.S_IMODE(home.stat().st_mode) == 0o700`.
  - `test_preparing_a_path_outside_home_creates_nothing`: home still does not exist.
  - `test_a_home_that_cannot_be_written_is_one_sentence`: parametrised: home is a file; home is mode
    `0o500` (restore the mode afterwards) → `HomeError` matching `cannot write to`.

- [ ] **Step 3: Run** `uv run pytest tests/test_home.py`. Expected: import error for `lazyapply_core.home`.

- [ ] **Step 4: Implement `home.py`, then `config.py`:**
  - `model_config` loses `env_file`; `load_settings` builds `Settings(_env_file=env_file())`. The
    `type: ignore[call-arg]` needs its comment: pydantic-settings takes `_env_file` at runtime only.
  - `data_dir`, `cache_dir`, `out_dir`, `jobs_dir` become `Field(default_factory=...)` on `home_dir()`.
    `data_dir` defaults to `home_dir() / "profiles"`; its docstring says no profile is chosen until
    the command line does it.
  - `REPO_ROOT` stays; its docstring says: the golden set, the sample in a clone, and tests only.
  - `run_for` calls `prepare_private(settings.cache_dir)` and turns `HomeError` into `abort`.
  - Both "add it to .env" messages name the file: `add it to {shown(env_file())}`.
  - In `test_cli_cache_dir.py`, "nothing outside the override" now asserts the home was not created.

- [ ] **Step 5: Run the full suite.** Expected: pass.
- [ ] **Step 6: Commit (after the gate)** `feat: keep settings, cache, queue and output in a home folder`.

### Task 2: Choosing a profile

**Files:**
- Modify: `home.py`, `ingest/profile.py`, `cli/_shared.py`, `cli/profile.py`, `cli/__init__.py`, and
  every command with `--data-dir`: `embed`, `ingest`, `search`, `requirements`, `pack`, `fit`, `cv`,
  `plan`, `moves`, `revise`, `eval`, `cost`, `tui`, `evidence list`, `evidence show`, `profile show`
- Test: `core/tests/test_choose_profile.py`, `core/tests/test_cli_profiles.py`,
  `core/tests/home_fixtures.py` (builder, imported by bare name)

**Interfaces:**
- Consumes: Task 1.
- Produces, in `home.py`:
  - `profiles_dir() -> Path`; `profile_names() -> tuple[str, ...]` — sorted folder names, ignoring
    files and names starting with `.`.
  - `default_profile() -> str | None` — the stripped content of `default-profile`; if absent or
    blank, the only profile when there is exactly one; else `None`.
  - `set_default_profile(name: str) -> None` — atomic write; `HomeError` for an unknown name.
  - `choose_profile(name: str | None) -> Path` — the profile's folder, or `HomeError`.
- Produces, in `ingest/profile.py`: `require_matching_id(folder: Path) -> None` — `ParseError` when the
  folder's name is not its `profile_id`.
- Produces, in `cli/_shared.py`: `ProfileName` (option `--profile`) and
  `settings_for(data_dir: Path | None, profile_name: str | None, cache_dir: Path | None = None) -> Settings`.
  Command parameters are called `profile_name`: several commands already have a local `profile`.
- Produces, in `home_fixtures.py`: `add_profile(home: Path, name: str, *, profile_id: str | None = None) -> Path`
  — copies the example's `profile.json`, `evidence/` and `roles/` to `home/profiles/<name>` and sets
  `profile_id` (default: `name`).

Messages, exact, names comma-separated and in order; `{home}` and `{profiles}` go through `shown`:

```
profiles/ missing     no home folder at {home}; run `lazyapply init` first
profiles/ empty       no profiles in {profiles}; run `lazyapply init` first
unknown name          no profile named 'x'; there are: a, b
stale default         default-profile names 'x', which does not exist; there are: a, b
several, no default   several profiles and no default: a, b. Pass --profile, or run `lazyapply profile use <name>`
both options          pass --profile or --data-dir, not both
id mismatch           profile folder 'x' holds profile_id 'y' in profile.json; make them the same
```

- [ ] **Step 1: Write the failing tests.** `test_choose_profile.py`:
  - `test_a_named_profile_beats_the_default`; `test_the_default_beats_nothing_named`;
    `test_the_only_profile_needs_no_default`: each asserts the returned folder.
  - `test_several_profiles_and_no_default_stops_with_the_names`, `test_a_stale_default_stops_with_the_names`
    (two profiles plus a default of `gone`, and again with one profile left),
    `test_an_unknown_name_stops_with_the_names` (also for `"../software"`: names are looked up, never
    joined into a path).
  - `test_no_home_says_to_run_init`: also when the home exists but holds only `.cache/`.
  - `test_hidden_folders_and_files_are_not_profiles`: `.dana-levi.tmp/` and `.DS_Store`.

  `test_cli_profiles.py`, through `CliRunner`:
  - `test_every_command_with_data_dir_takes_profile`: walk `typer.main.get_command(app)` recursively;
    the set of commands having `--data-dir` is non-empty and equals the set having `--profile`.
  - `test_profile_and_data_dir_together_are_refused`, `test_a_copied_folder_with_the_old_id_is_refused`
    (`add_profile(home, "copy", profile_id="dana-levi")`), and `test_data_dir_is_exempt_from_the_id_check`.
  - `test_data_dir_needs_no_init`: `fit --data-dir EXAMPLE --fake --in-memory`, no home → exit 0, and a
    following `fit` without `--data-dir` exits 1 with `lazyapply init`.
  - `test_profile_list_marks_the_default` and `test_profile_use_writes_the_default`: `use b` → the file
    holds `b`; `use nope` → exit 1 and the file is unchanged.
  - `test_eval_without_the_golden_set_says_it_needs_a_clone`: patch `DEFAULT_GOLDEN_PATH` in
    `cli.eval` to a missing file → one line containing `needs a clone of the repository`.
  - `test_eval_on_a_profile_without_the_labelled_postings_is_one_sentence`: the profile's `roles/`
    deleted → exit 1 naming the missing file, `result.exception` is a `SystemExit`.

  Every refusal asserts `exit_code == 1` and the exact message above.

- [ ] **Step 2: Run them.** Expected: fail on missing names, then on `No such option: --profile`.
- [ ] **Step 3: Implement.** `settings_for` refuses both options, then uses `data_dir` as given, or
  `choose_profile` followed by `require_matching_id`; it turns `HomeError` and `ParseError` into
  `abort`. `profile list` prints one name per line, the default prefixed `* ` and the others by two
  spaces. In `eval_`, check the golden path before `load_golden`, and raise `GoldenError` for a
  missing posting in both `_measure` and `measure_cv`.
- [ ] **Step 4: Run the full suite.** Expected: pass.
- [ ] **Step 5: Commit (after the gate)** `feat: choose a profile by name, with a default`.

### Task 3: One output folder per profile, and CVs that know their profile

**Files:**
- Modify: `applications.py`, `domain/manifest.py`, `compose/nodes.py:447`, `service/stored.py`,
  `service/revise.py`, `service/moves.py`, `jobs/run.py:135`, `cli/cv.py`, `cli/revise.py`, `cli/tui.py`,
  `tui/session.py`, `tui/queue.py:207`, `tui/review/screen.py:142,284-310`
- Test: `core/tests/test_two_profiles.py`; update the callers in `tui_fixtures.py`,
  `review_fixtures.py`, `service_fixtures.py`, `test_jobs_run.py`, `test_tui_review.py`, `test_tui_stale_cv.py`

**Interfaces:**
- Produces: `output_dir(settings: Settings, profile_id: str, explicit: Path | None = None) -> Path` in
  `applications.py`: `explicit` exactly as given, else `settings.out_dir / profile_id` after
  `prepare_private`.
- `CvManifest.profile_id: str | None = None`.
- `current_cv(plan_key, *, deps, profile_id: str)`, `undo_cv(plan_key, *, deps, profile_id: str)`,
  `redo_cv(plan_key, *, deps, profile_id: str)`,
  `revisable_cv(plan_key, evidence, *, deps, profile_id: str)`. Required, so no caller can forget it.
  `revise_cv`, `available_moves` and `export_job` already take the `Profile` and pass its id.
- `Session.out_dir: Path`, set by `cli/tui.py` through `output_dir`. The queue and the review screen
  use it instead of `settings.out_dir`.

- [ ] **Step 1: Write the failing tests** (`test_two_profiles.py`, two profiles `software` and
  `mechanical` made with `add_profile`, both named Dana Levi, offline, `--top-k 5`, seeded role cache):
  - `test_one_posting_from_two_profiles_gives_two_pdfs`: `cv` with each → one PDF under
    `home/out/software/*/` and one under `home/out/mechanical/*/`.
  - `test_the_tui_and_cv_write_to_the_same_folder`: capture the `Session` by patching
    `LazyApplyApp.run`; its `out_dir` is the parent of the folder `cv` made.
  - `test_an_explicit_out_dir_gets_no_profile_folder`.
  - `test_a_key_from_another_profile_changes_nothing`: parametrised over `moves`, `revise --target …
    --move shorter` and `revise --undo` (after one real revision). Run with `--profile mechanical` on
    the key of `software` → exit 1 with `this CV belongs to profile 'software', not 'mechanical'`; the
    `current` file, the version folders and every byte under `out/` are unchanged.
  - `test_a_cv_stored_before_profiles_were_recorded_is_not_checked`: remove `profile_id` from
    `manifest.json` → `moves` with its own profile exits 0.
- [ ] **Step 2: Run them.** Expected: the first finds no `out/software`; the undo case exits 0.
- [ ] **Step 3: Implement.** The profile check sits in `current_cv`, before the evidence check in
  `revisable_cv`, so the message names the profile and not "the evidence has changed". `revise --undo`
  now loads the profile before calling `undo_cv`. Both `--out-dir` help texts say
  `out/<profile>/ in the home folder`.
- [ ] **Step 4: Run the full suite.** Expected: pass.
- [ ] **Step 5: Commit (after the gate)** `feat: separate output per profile and refuse another profile's CV`.

**GATE 1.** Show, with `LAZYAPPLY_HOME` in the scratchpad: two profiles, `profile list`, the same
posting exported from both, and a refused `revise`. Stop.

---

# Gate 2 — in-memory search by default

### Task 4: One way to open a store

**Files:**
- Modify: `config.py` (`qdrant_url: str = ""`), `store/__init__.py`, `store/memory.py`, `store/qdrant.py`,
  `store/base.py`, `ingest/pipeline.py`, `service/deps.py`, `cli/_shared.py`, `cli/ingest.py`,
  `cli/pack.py`, `cli/eval.py`, `cli/_eval_cv.py`, `cli/_eval_revise.py`, and every command taking `InMemory`
- Test: `test_vector_store_contract.py`, `test_service_deps.py`, `test_cli_ingest.py`; delete
  `--in-memory` / `in_memory=` from every test file that passes it (`grep -rln "in.memory" tests`)

**Interfaces:**
- `build_store(settings: Settings) -> VectorStore` — Qdrant when `settings.qdrant_url` is set, else a
  **new, empty** `InMemoryStore`. The per-process shared store goes: it would serve old evidence.
- `open_store(settings: Settings, *, embedder: CachedEmbedder) -> VectorStore` in `ingest/pipeline.py`
  — `build_store`, filled by `ingest` when there is no server. The only place that decides this.
- `build_deps(settings, *, fake, run)`; `measure_cv(cases, settings, *, fake, real, no_telemetry)`.
- `clamp_score(score: float) -> float` in `store/base.py` — `min(score, 1.0)`.

- [ ] **Step 1: Write the failing tests.**
  - `test_a_score_rounded_past_one_is_returned_as_one` (memory): upsert and search the vector
    `(1.0000001, 0.0)` → the score is `1.0`. For Qdrant, a stub client whose `query_points` returns one
    hit with `score=1.00000009` → `1.0`, with no server.
  - `test_without_a_url_the_store_is_in_memory_and_full`: `open_store` →
    `count(profile_id="dana-levi")` equals the number of example blocks.
  - `test_evidence_edited_between_two_runs_is_found`: `search --fake` on a copy of the example, add a
    block to an `.md`, run again in the same process → the new evidence id is listed with `-n 50`.
    Replaces `test_in_memory_ingest_runs_once_per_process`.
  - `test_a_second_start_embeds_nothing`: `build_deps` twice with a counting inner embedder → the
    second run sends 0 texts.
  - `test_with_a_url_nothing_is_ingested_on_start`: `qdrant_url` set, `build_store` patched to return an
    empty `InMemoryStore` → `open_store` leaves its count at 0.
  - `test_ingest_without_a_server_says_search_is_in_memory`: the output has the parsed, embedded and
    cached lines, then `search    in memory, nothing to upload`.
  - `test_in_memory_is_no_longer_an_option`: no command offers it.
- [ ] **Step 2: Run them.** Expected: failures on the missing `open_store` and a `ValidationError` for
  the score.
- [ ] **Step 3: Implement.** `search`, `pack`, `_measure`, `measure_cv` and `build_deps` call
  `open_store`. `ingest` calls `build_store` and then `ingest`, or it would fill the store twice, and
  prints `stored    N points in '<alias>'` only with a server. `_eval_revise._deps` copies its settings
  with `qdrant_url=""`: it always ran in memory. `search` suggests running `ingest` only with a server.
- [ ] **Step 4: Run the full suite**, then `grep -rn "in.memory" src` — only the store itself and prose.
- [ ] **Step 5: Commit (after the gate)** `feat!: search in memory unless QDRANT_URL is set`.

### Task 5: A fake extraction is never stored

**Files:**
- Modify: `retrieve/requirements.py`, `service/fit.py`, `cli/pack.py`, `cli/requirements.py`,
  `cli/eval.py`, `cli/_eval_cv.py`
- Test: `core/tests/test_requirements.py`, `core/tests/test_service_fit.py`

**Interfaces:** `extract_role(role_text, *, extractor, cache_dir, store: bool = True) -> Role`. With
`store=False` the cache is still read, so seeded real extractions work offline, and nothing is written.

- [ ] **Step 1: Write the failing tests.**
  - `test_an_unstored_extraction_leaves_no_file`: `store=False` → `cache_dir` has no files; a following
    call with another `FakeExtractor` and `store=True` returns that one's title.
  - `test_a_fake_fit_leaves_nothing_for_a_real_one`: `check_fit` with fake `Deps` on an uncached posting
    → `deps.roles_cache` is missing or empty.
- [ ] **Step 2: Run them.** Expected: `TypeError` for `store`, then a file found.
- [ ] **Step 3: Implement**: callers pass `store=not fake` (`store=not deps.fake` in `check_fit`).
  Titles, rankings, bullets and CVs need no change: their keys carry the model id, and the fake has its
  own. Judgments need none either: the fake judge is never cached.
- [ ] **Step 4: Run the full suite.** A test that relied on a fake extraction being stored gets
  `seeded_cache` instead.
- [ ] **Step 5: Commit (after the gate)** `fix: never store a fake extraction where a real run reads it`.

**GATE 2.** Show: Docker stopped, `fit --fake` on the example, an evidence edit found by the next
`search`, and an empty `roles/` after a fake run. Stop.

---

# Gate 3 — `init`, and the sample in the package

### Task 6: The files `init` creates

**Files:**
- Create: `core/src/lazyapply_core/scaffold.py`, `core/src/lazyapply_core/evidence_guide.md`,
  `core/tests/test_scaffold.py`
- Modify: `core/pyproject.toml`

**Interfaces:**
- Consumes: `home.py`.
- Produces:
  - `SAMPLE_PROFILE = "dana-levi"`.
  - `sample_dir() -> Path` — `lazyapply_core/example` beside the module when installed, else
    `REPO_ROOT / "data/example"`.
  - `own_profiles() -> tuple[str, ...]` — `profile_names()` without the sample.
  - `create_missing(profile: Profile | None) -> tuple[Path, ...]` — what it created, in the order: new
    `profile.json`, the sample folder, `EVIDENCE.md`, `.env`.

Packaging. Tried on 2026-12-17: both `uv tool install <clone>/core` and `uv sync` work with it, and an
editable install still reads `data/example` from the clone.

```toml
[tool.hatch.build.targets.wheel.force-include]
"../data/example" = "lazyapply_core/example"
```

- [ ] **Step 1: Write the failing tests.**
  - `test_a_first_run_creates_everything`: the four paths in order, `profiles/software/evidence/` empty,
    home mode `0o700`, `.env` mode `0o600`, `default_profile() == "software"`.
  - `test_the_new_profile_holds_only_what_was_typed`: the JSON's keys are exactly `profile_id`, `name`,
    `headline`, `location`, `email`, and `load_profile` accepts it.
  - `test_a_second_run_touches_nothing`: edit `profile.json`, one of the sample's `.md` files,
    `EVIDENCE.md` and `.env`; run again → `()` and every byte is the same.
  - `test_a_deleted_file_comes_back_alone`: delete `EVIDENCE.md` → only it is returned.
  - `test_a_cut_off_copy_is_not_taken_for_a_profile`: patch `os.replace` in `scaffold` to raise
    `OSError` → `profile_names() == ()`; a run without the patch succeeds.
  - `test_the_sample_has_no_cache_folder`: `profile.json`, `evidence/` and `roles/` only.
  - `test_the_guides_example_is_valid_evidence`: the first `markdown` code fence in
    `evidence_guide.md` goes through `parse_evidence` and gives at least one block.
  - `test_the_first_own_profile_becomes_the_default_only_once`: a default already set is kept.
- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement.** A folder is built as `profiles/.<name>.tmp` (a leftover one is removed
  first) and renamed into place, so it exists whole or not at all. `default-profile` is written when
  it is missing and there is exactly one own profile. `.env` is opened with `O_CREAT | O_EXCL` and
  mode `0o600`; its content is a comment naming where to get a Voyage key, `VOYAGE_API_KEY=`, and
  `MODEL_BACKEND` and `ANTHROPIC_API_KEY` commented out. The guide covers: one `##` block per story, the
  front matter for a job and for a project (from `ingest/parser.py`), `tags`, that `company` must match
  a position in `profile.json`, how to add those positions, and writing real numbers.
- [ ] **Step 4: Run the full suite.** Expected: pass.
- [ ] **Step 5: Commit (after the gate)** `feat: ship the sample and create a home from it`.

### Task 7: `lazyapply init`

**Files:**
- Create: `core/src/lazyapply_core/checks.py`, `core/src/lazyapply_core/cli/init.py`,
  `core/tests/test_cli_init.py`
- Modify: `cli/__init__.py`

**Interfaces:**
- Consumes: `create_missing`, `own_profiles`, `SAMPLE_PROFILE`, `shown`, `env_file`, `load_settings`.
- Produces, in `checks.py`: frozen dataclass `Check(ok: bool, text: str)`; `renderer_check() -> Check`,
  which imports WeasyPrint inside the function and turns its `RuntimeError` (which includes
  `FontUnavailableError`) into a missing check with
  `brew install pango gdk-pixbuf libffi` or the font's name; `claude_check() -> Check`, which uses
  `shutil.which` only; `key_check(settings: Settings) -> Check`.
- Options of `init`: `--profile`, `--full-name`, `--email`, `--location`, `--headline`.

- [ ] **Step 1: Write the failing tests** (the checks patched, except in their own tests):
  - `test_the_questions_make_a_profile`: input `software\nDana Levi\ndana@example.com\nTel Aviv\nSenior
    Full-Stack Engineer\n` → exit 0, and the output has the `created`, check and `Next:` lines in the
    spec's wording and order.
  - `test_enter_names_the_profile_main`.
  - `test_options_replace_every_question`: all five options, empty stdin → exit 0, no question printed.
    The same command again → exit 0, and the files are unchanged.
  - `test_a_second_run_asks_nothing_and_checks_again`.
  - `test_a_named_new_profile_is_added_beside_others`: `--profile mechanical` plus the other options →
    both exist and the default is unchanged.
  - `test_giving_up_at_a_question_creates_nothing`: input ends after the name → exit 1, no home.
  - `test_a_bad_answer_is_asked_again`: `My Profile` then `software`, and `dana` then
    `dana@example.com` → exit 0. As options, each is one sentence and exit 1, with nothing created.
  - `test_the_samples_name_is_refused`: `--profile dana-levi` with no home → exit 1.
  - `test_the_renderer_loads_before_the_first_question`: `renderer_check` patched to raise `SystemExit`
    → no question in the output.
  - `test_a_missing_check_does_not_fail_init`: all three missing → exit 0 and three `missing` lines.
  - `test_the_key_is_never_printed`: `VOYAGE_API_KEY=secret-value` in the environment → `ok`, and
    `secret-value` is not in the output.
  - `test_a_home_that_cannot_be_written_is_one_sentence`.
- [ ] **Step 2: Run them.** Expected: `No such command 'init'`.
- [ ] **Step 3: Implement** in this order: `renderer_check()`, the questions, `create_missing`, print.
  Validate one field at a time through the `Profile` model's own field types, as `typer.prompt`'s
  `value_proc`, so a rule is not written twice. Text fields must not be blank. `Next:` is printed only
  when something was created. With `MODEL_BACKEND=api`, the claude line becomes a check of
  `ANTHROPIC_API_KEY`.
- [ ] **Step 4: Run the full suite.** Expected: pass.
- [ ] **Step 5: Commit (after the gate)** `feat: lazyapply init`.

**GATE 3.** Show, in a scratchpad home: `init` twice, `profile.json` edited in between, then
`lazyapply tui --profile dana-levi --fake --top-k 5`. Stop.

---

# Gate 4 — install, documents, and the owner's data

### Task 8: Documents

**Files:** `README.md`, `docs/how-it-works.md`, `docs/diagrams/{setup,check}.svg` and their built
versions, `CLAUDE.md`, `.claude/rules/{data-privacy,workflow,naming-structure}.md`, `docker-compose.yml`
(a comment), and `.env.example` (the owner)

- [ ] **Step 1: README** (at most 230 lines; it has 231 now). "Run it" becomes the spec's three
  commands, `brew install pango gdk-pixbuf libffi`, where the key goes, and `uv tool upgrade
  lazyapply-core`. Say that first use needs Claude Code logged in. Developing from a clone keeps `uv
  sync` and `--data-dir ../data/example`. Remove Docker and `--in-memory`. "Where things are" describes
  `~/LazyApply`. Qdrant becomes optional in the stack table and in both diagrams' alt text.
- [ ] **Step 2: Diagrams.** In the sources, `Qdrant · evidence_v1` → `Vector store` and
  `data/profile.json` → `profile.json`, with the `aria-label`s. Run `python docs/diagrams/build.py` and
  look at the results.
- [ ] **Step 3: `docs/how-it-works.md`**: search in memory by default and why not Qdrant local mode (its
  one-process lock); "What lands in Qdrant" applies when `QDRANT_URL` is set; the new paths.
- [ ] **Step 4: `CLAUDE.md` and rules**: commands (`init`, `profile list/use`, `--profile`; no
  `--in-memory`), structure (the new modules), roadmap step 3 built, with in-memory search in place of
  Qdrant local mode. `data-privacy.md`: real data lives in `~/LazyApply`, and never in the repo.
  `workflow.md`: the check command without `--in-memory`. `naming-structure.md`: only `home.py` knows
  where the home is.
- [ ] **Step 5: Ask the owner to edit `.env.example`**: remove `QDRANT_URL` or comment it out as
  optional, and say that the file belongs at `~/LazyApply/.env`, where `init` creates it.
- [ ] **Step 6: Verify.** `grep -rnE -- "--in-memory|docker compose up" README.md CLAUDE.md .claude docs/how-it-works.md`
  finds only the optional-server text. `wc -l README.md` ≤ 230. Run each README command as written, on
  the sample.
- [ ] **Step 7: Commit (after the gate)** `docs: install, init and the home folder`.

### Task 9: Install from the branch, then move the owner's data

By hand, with the owner. No code, and nothing here is committed.

- [ ] **Step 1: Ask the owner to approve pushing the branch**: installing from GitHub needs it there.
- [ ] **Step 2: Install into empty folders** (`S` = a scratchpad folder):

```bash
export UV_TOOL_DIR=$S/tools UV_TOOL_BIN_DIR=$S/bin LAZYAPPLY_HOME=$S/home
uv tool install "git+https://github.com/Michael-Uzan/lazy-apply@feat/home-folder#subdirectory=core"
cd $S && bin/lazyapply init
bin/lazyapply cv $S/home/profiles/dana-levi/roles/strong-match.txt --profile dana-levi --fake --top-k 5
bin/lazyapply eval --profile dana-levi --fake
```

  Expected: the questions are asked once, a one-page PDF lands under `$S/home/out/dana-levi/`, and `eval`
  says it needs a clone. Open the PDF. Nothing is written inside `$S/tools`.
- [ ] **Step 3: The TUI and a command together.** Owner: `tui --profile dana-levi --fake --top-k 5` in
  one terminal, the `cv` line in another. Both work.
- [ ] **Step 4: Copy the owner's data** — only after they say go, and only if `~/LazyApply` does not
  exist. Copy, never move.

```bash
mkdir -m 700 ~/LazyApply && mkdir ~/LazyApply/profiles ~/LazyApply/out
cp -Rp data/michael data/michael-mechanical ~/LazyApply/profiles/
cp -Rp .cache jobs ~/LazyApply/
```

  Each folder in `out/` goes to `~/LazyApply/out/<profile>/`: the profile of the job whose
  `exported_path` points into it, otherwise ask the owner. The owner copies `.env` personally, without
  `QDRANT_URL` or `DATA_DIR`.
- [ ] **Step 5: Remove the canned extractions from the copy only.** In `~/LazyApply/.cache/roles/`, the
  files whose requirement ids are exactly those of `canned_extractor()`. Expected: 3, counted on
  2026-12-17. Show the list before deleting.
- [ ] **Step 6: Finish the home.** In a new shell, so that Step 2's `LAZYAPPLY_HOME` is gone, and from
  `core/` with `uv run`, because the owner installs the tool for real after the merge. `lazyapply init` asks nothing and adds only what is missing. Then
  `lazyapply profile use <the owner's choice>` and `lazyapply profile list`.
- [ ] **Step 7: Prove the cache moved.** Count the lines of `~/LazyApply/.cache/usage.jsonl` with
  `"cached": false` and a `provider` other than `"voyage"` (Claude Code calls are logged under their own
  provider name, not `anthropic`). Run `uv run lazyapply cv` on a posting the owner already
  has a CV for, with the same profile and `--top-k`, and `--out` in the scratchpad. Count again.
  Expected: the same count, and `reused` in the output. If not, stop and find out why before going on.
- [ ] **Step 8: Tell the owner** that the originals in the repo are untouched and theirs to delete, and
  that jobs exported earlier still point at the old `out/` until exported again.
- [ ] **Step 9: Open the PR** once approved, in the format of `.claude/rules/workflow.md`. Never merge.

**GATE 4.** Stop. The owner merges.
