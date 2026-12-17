# TUI Settings Screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `s` on the dashboard opens a screen that changes nine settings shared by every profile, saved in
`~/LazyApply/settings.json`, read by the CLI too, and used from the next posting on.

**Architecture:** `settings_file.py` reads and writes the raw JSON; `config.load_settings` layers it between
the environment and `.env`; `preferences.py` validates and saves one change. The four CV limits travel as a
frozen `CvLimits` in `Deps`, beside the thresholds. In the TUI, a saved change is a message to the app, which
gives the queue, the reviser and the dashboard a new `Session`.

**Tech Stack:** Python 3.12, pydantic-settings 2.16, Textual 8.2, pytest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-17-tui-settings-design.md`

**Branch:** `feat/tui-settings` (exists, holds the spec).

## Global Constraints

- Paths below are under `core/`; source paths are under `core/src/lazyapply_core/`. Run commands from `core/`.
- Before every commit: `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
- **Three gates. At each: explain, show it running, wait for the owner. Commit only after approval**, staging
  file by file, never `git add -A`. The commit commands below run after the gate's approval.
- Never read `.env`, `.env.*` or `.secrets`, in the repo or a home. Manual runs set `LAZYAPPLY_HOME` to a
  scratch folder. Examples and tests use `data/example/` only.
- No code path writes `.env`. No message shows a setting's value: it may be a key pasted in the wrong place.
- Precedence: command option, environment variable, `settings.json`, `.env`, default.
- Every settings error is one sentence and exit code 1 in every command, never a traceback.
- Every test docstring names the wrong implementation it catches. Module docstrings carry the design argument.
  One blank line before `return`, no logic inline in a `return`. Files ≤ ~200 lines of logic. mypy strict on `src`.

The nine settings, with the names used in the file and in code:

| Name | Default | Accepts | Label |
|---|---|---|---|
| `out_dir` | `~/LazyApply/out` | absolute or `~/…` | Output folder |
| `default_mode` | `deep` | `deep`, `quick` | New postings open as |
| `max_years_back` | 15 | 1–50 | Years back |
| `max_positions` | 7 | 1–7 | Max jobs |
| `min_projects` | 2 | 0–3 | Minimum projects |
| `max_revisions` | 20 | 1–100 | Revisions per CV |
| `thresholds.generate_at` | 0.80 | 0–1 | Write a CV from coverage |
| `thresholds.min_score` | 70 | 0–100 | and from score |
| `thresholds.skip_below` | 0.60 | 0–1 | Borderline from coverage |

## Decided while planning — for the owner to confirm

1. **An output folder that cannot be written stops `cv`, `revise` and `tui` at the start**, for example on an
   unplugged drive. The check runs before anything is paid for. Commands that write no CV are not affected.
2. **Typing `0.8` for a percentage is refused** with "write 80 for 80%", not saved as 0.8%.
3. **A folder dragged in from Finder works**: the terminal pastes it with backslashes or quotes, which are removed.

## Review Focus

1. **A fraction typed where a percentage is meant** (`0.8`): refused with a hint. Task 4,
   `test_a_fraction_is_refused_for_a_percentage`.
2. **A letter that is also a key, typed into a field** (`j`, `k`, `d` in a folder name): it is typed, and does
   not move or reset. Task 4, `test_keys_typed_into_a_field_are_text`.
3. **`settings.json` broken by hand while the TUI is open**, then a change on the screen: refused, and the
   broken file is left for the user to fix. Task 3, `test_a_broken_file_is_not_overwritten`.
4. **The output folder is on a drive that is not there**: one sentence before any model call. Task 1,
   `test_a_missing_drive_stops_before_anything_is_paid_for`.
5. **A path dragged from Finder** (`/Users/dana/My\ CVs`, or in quotes): the real folder, not one with a
   backslash in its name. Task 4, `test_a_dragged_path_is_cleaned`.

## File Map

```
src/lazyapply_core/
  settings_file.py     NEW  read and write settings.json; which names it may hold. Imports home, atomic only
  preferences.py       NEW  change one setting, checked as a whole; read one by name
  config.py            fields and ranges, CvLimits, BadSettings, the settings.json layer, source_of
  home.py              settings_file(), require_writable()
  applications.py      output_dir() checks a folder outside the home
  service/deps.py, plan.py, generate.py, revise.py     Deps.limits, read from there
  compose/pipeline.py  plan_for, with_projects, compose_cv take limits
  evals/cv.py          shipped limits
  cli/_shared.py, init.py, eval.py, cv.py, _eval_print.py   errors, eval without the file, cut reasons
  jobs/states.py       doesnt_fit -> queued
  tui/settings_menu.py    NEW  labels, help, common values; text <-> value. No widgets
  tui/settings_screen.py  NEW  the screen
  tui/session.py, app.py, queue.py, reviser.py, dashboard.py, paste.py, fit_result.py
tests/
  test_settings_file.py, test_preferences.py, test_limits.py, test_measured_projects.py,
  test_settings_menu.py, test_tui_settings.py, test_tui_settings_live.py      NEW
```

---

# Gate 1 — the file

### Task 1: `settings.json` in every command

**Files:** Create `settings_file.py`, `tests/test_settings_file.py`. Modify `config.py`, `home.py`,
`applications.py`, `cli/_shared.py`, `cli/init.py`, `cli/eval.py`.

**Interfaces (produces):**
- `home.settings_file() -> Path` — `home_dir() / "settings.json"`.
- `home.require_writable(folder: Path) -> None` — raises `HomeError("cannot write to <shown folder>")` if
  `folder` exists and is not a writable folder, or its nearest existing parent is not one. Creates nothing.
- In `settings_file.py`:
  - `OFFERED: tuple[str, ...]` — the nine names, in the table's order.
  - `class SettingsFileError(ValueError)`
  - `read_saved() -> dict[str, Any]` — `{}` if there is no file. Raises `SettingsFileError`.
  - `write_saved(values: Mapping[str, Any]) -> None` — `prepare_private`, then `write_text_atomic` of indented
    JSON with a final newline. Raises `HomeError` or `OSError`.
- In `config.py`:
  - `class CvLimits(BaseModel)`, frozen: `max_years_back`, `max_positions`, `min_projects`, `max_revisions`,
    defaulting to the existing constants, which stay as the one place each number and its reason live.
  - `Settings` gains those four fields and `default_mode: Mode = Mode.DEEP`, with the table's ranges
    (`max_positions` uses `le=MAX_POSITIONS`), and a property `limits -> CvLimits`.
  - `MIN_PROJECTS_CEILING = 3`, with the spec's measurement in its docstring. It is the `le` of `min_projects`.
  - `class Source(StrEnum)`: `ENVIRONMENT`, `SAVED`, `ENV_FILE`, `DEFAULT`.
  - `source_of(name: str, saved: Mapping[str, Any]) -> Source` — the highest source that holds `name`. For a
    threshold, whether that one is in the `THRESHOLDS` value. The error text and the screen both use it.
  - `class BadSettings(ValueError)` — the only error `load_settings` raises.
  - `load_settings(data_dir: Path | None = None, cache_dir: Path | None = None, *, saved: Mapping[str, Any] | None = None) -> Settings`
    — `None` reads the file; a mapping is used instead of it, so `{}` means "without the file".
- `cli._shared.settings_for(..., *, saved: Mapping[str, Any] | None = None)`, passed through.

- [ ] **Step 1: Write the failing tests** in `test_settings_file.py`. `save(home, text)` is a local helper that
  creates the home and writes the file; `.env` files are written the same way, in the test home.
  - `test_each_source_beats_the_one_below_it`: `.env` says `MAX_YEARS_BACK=9` → 9; add file `8` → 8; add
    environment `7` → 7; with none → 15.
  - `test_thresholds_merge_across_sources`: `.env` `THRESHOLDS={"min_score":60}`, file
    `{"thresholds":{"generate_at":0.75}}` → `(0.60, 0.75, 60)`.
  - `test_ranges_hold_at_both_ends`, parametrized over the four limits and the three thresholds: both ends load;
    one step outside each raises `BadSettings`. `generate_at` 0 is tried with `skip_below` 0, and `skip_below` 1 with
    `generate_at` 1, or the rule between them refuses first.
  - `test_write_from_below_borderline_is_refused`: `generate_at` 0.5 from the file against the default
    `skip_below` → `BadSettings`. Equal values load.
  - `test_an_unknown_key_is_named_without_its_value`: `{"voyage_api_key": "sk-secret"}` and
    `{"thresholds": {"generate": 0.7}}` → message contains `voyage_api_key` / `thresholds.generate`, not `sk-secret`.
  - `test_what_is_not_settings_is_one_sentence`, parametrized: `"{"`, `"[]"`, `""`, bytes `b"\xff"`, a folder
    in the file's place → `BadSettings` naming `settings.json` and "fix or delete".
  - `test_the_message_names_the_place_the_value_came_from`: the same bad `max_years_back` from the environment,
    the file and `.env` → "the environment", "settings.json", ".env".
  - `test_source_of_each_layer`: the four sources in turn, and `THRESHOLDS={"min_score":60}` in the environment marks
    `thresholds.min_score` and not `thresholds.generate_at`.
  - `test_a_tilde_is_expanded_from_any_source`: `OUT_DIR=~/CVs` in `.env`, and in the file → `Path.home() / "CVs"`.
  - `test_a_relative_output_folder_is_refused`: `"CVs"` → `BadSettings`.
  - `test_every_command_stops_in_one_sentence`, parametrized over `fit`, `cv`, `plan`, `cost`, `ingest`, `tui` and
    `init`, for a bad file, for `MODEL_BACKEND=secret-value`, and for `THRESHOLDS=secret-value` in the environment
    → exit code 1, `isinstance(result.exception, SystemExit)`, output starts `error: ` (for `init`, contains it),
    and never contains `secret-value`.
  - `test_eval_ignores_the_file`: `eval --retrieval-only --fake` output is the same with
    `{"thresholds": {"min_score": 100}}` saved as without.
  - `test_a_missing_drive_stops_before_anything_is_paid_for`: `out_dir` under a `0o500` folder → `cv` exits 1 with
    "cannot write to" and the cache folder holds no role, judgment or CV; `cost` still works.

- [ ] **Step 2: Run them.** `uv run pytest tests/test_settings_file.py -q` → fail on the missing module.

- [ ] **Step 3: Implement.**
  - The layer: `load_settings` builds a local subclass of `Settings` whose `settings_customise_sources` returns
    `(init, env, InitSettingsSource(settings_cls, init_kwargs=saved), dotenv)`. A closure, because a source gets
    no other way to receive a value per call. `Settings` itself never reads the file. Tried on 2026-12-17: this
    order works and nested thresholds merge.
  - `out_dir` gets a field validator: expand `~`, refuse a blank or relative path with "must be a full path, or
    start with ~/". It does not look at the disk, so an unplugged drive does not stop `cost`.
  - `Thresholds` gets a model validator: `generate_at >= skip_below`, else "generate_at must not be below skip_below".
  - `BadSettings` text: `<name>: <pydantic's msg without "Value error, "> (check <place>)`. Catch both
    `pydantic.ValidationError` and `pydantic_settings.SettingsError`; the second is what invalid JSON in an
    environment variable raises, and its name goes in the message too. Never use `str(ValidationError)`: it
    quotes the value.
  - `source_of`: ask `EnvSettingsSource(Settings)()` and `DotEnvSettingsSource(Settings, env_file=...)()` whether
    they hold the name. They return plain dicts, so `python-dotenv` need not be imported.
  - `settings_for` and `tui`/`cv`/`revise` turn `BadSettings` into `abort`. `cli/init.py` drops its own
    `ValidationError` handling for the same error. `eval` passes `saved={}`.
  - `output_dir` calls `require_writable` on the result when no explicit folder is given.

- [ ] **Step 4: Run** the new tests, then `tests/test_cli_init.py tests/test_home.py tests/test_verdict.py` → pass.

- [ ] **Step 5: Commit** `feat: read settings.json in every command`.

### Task 2: The limits reach the CV

**Files:** Create `tests/test_limits.py`, `tests/test_measured_projects.py`. Modify `service/deps.py`,
`service/plan.py`, `service/generate.py`, `service/revise.py`, `compose/pipeline.py`, `evals/cv.py`, `cli/cv.py`,
`tests/test_service_revise.py`, `tests/test_service_plan.py`, `tests/test_compose_cutoff.py`, `tests/test_cli_cv.py`.

**Interfaces:**
- Consumes: `CvLimits`, `Settings.limits`.
- Produces: `Deps.limits: CvLimits`, set by `build_deps` from `settings.limits`.
  `plan_for(..., limits: CvLimits)` and `with_projects(..., limits: CvLimits)`, both required, so mypy finds a
  caller that forgets. `compose_cv(..., limits: CvLimits = CvLimits())`, defaulted because some fifty tests of other
  things call it. `apply_cutoff` and `apply_floor` already take the numbers and do not change.

- [ ] **Step 1: Write the failing tests.** In `test_limits.py`, built with `service_fixtures.fit_for` and
  `dataclasses.replace(deps, limits=CvLimits(...))`:
  - `test_max_jobs_cuts_the_cv`: `max_positions=1` → `plan_cv(...).selection` has one employment position, and
    `cut` holds the other with `TOO_MANY`.
  - `test_plan_and_cv_agree_on_the_key`: with `max_positions=1, min_projects=0`, `plan_cv(...).plan_key ==
    generate_cv(...).plan_key`, and it differs from the key with default limits.
  - `test_a_limit_that_cuts_nothing_reuses_the_cv`: generate, then again with `max_years_back=49` → `reused` is
    true and the counting composer's `writes` did not change.
  - `test_years_back_reaches_the_plan`: `career` fixture with a job that ended 12 years before `NOW`;
    `max_years_back=10` cuts it as `TOO_OLD`, 15 does not.
  - `test_min_projects_reaches_the_plan`: `test_cli_projects`' extra projects, moved into `service_fixtures` as
    `data_with_projects(tmp_path)`; `min_projects=3` plans 3 projects, `0` plans only the matched one.
  - `test_the_plan_command_says_the_number_in_use`: `settings.json` `{"max_positions": 1}`, `plan` prints
    "beyond the newest job"; with 2 or more it prints "beyond the newest 2 jobs".
  - In `test_service_revise.py`, the four `monkeypatch.setattr(...MAX_REVISIONS_PER_CV...)` become
    `started.deps = dataclasses.replace(started.deps, limits=CvLimits.model_construct(max_revisions=...))`.
  - In `test_measured_projects.py`, `test_three_projects_still_fit_a_seven_job_cv`: `career` with five added jobs and
    four two-block projects of about 190 characters a block, floored at `MIN_PROJECTS_CEILING`, composed with
    `FakeComposer`, through `render_to_fit` → no violations, one page, seven jobs. For both the weak and the strong
    posting. Its docstring gives the measurement: at 5 the page fails, at 4 it uses every trim.

- [ ] **Step 2: Run them** → fail with `unexpected keyword argument 'limits'`.

- [ ] **Step 3: Implement.** `_require_room` reads `deps.limits.max_revisions`. `cli/cv.py` replaces the
  `_CUT_REASONS` constant with `_cut_reason(reason: CutReason, limits: CvLimits) -> str`. `evals/cv.py` passes
  `CvLimits()` to `plan_for` and `with_projects`: it measures what ships.

- [ ] **Step 4: Run the full check** → pass.

- [ ] **Step 5: Show gate 1.** In a scratch home with the sample: `plan` on `strong-match.txt`; then
  `{"max_positions": 1}` in `settings.json` and `plan` again, showing the cut line and the new key; then a typo in
  the file, showing the sentence. **Stop and wait.**

- [ ] **Step 6: Commit** `feat: take the CV limits from settings`.

---

# Gate 2 — the screen

### Task 3: Changing one setting

**Files:** Create `preferences.py`, `tests/test_preferences.py`.

**Interfaces:**
- Consumes: `read_saved`, `write_saved`, `OFFERED`, `load_settings(saved=)`, `source_of`,
  `require_writable`.
- Produces:
  - `value_of(settings: Settings, name: str) -> object` — follows the dot.
  - `change(name: str, value: object, *, current: Settings) -> Settings`
  - `reset(name: str, *, current: Settings) -> Settings`
  - Both reread the file, alter one key, load the whole result with `current`'s `data_dir` and `cache_dir`, check
    the folder if `name` is `out_dir`, and only then write. They return the settings now in force. They raise
    `BadSettings`, `HomeError` or `OSError`, with the file unchanged.

- [ ] **Step 1: Write the failing tests:**
  - `test_a_change_is_saved_and_returned`: `change("max_years_back", 10)` → returned and reloaded settings say 10;
    the file is exactly `{"max_years_back": 10}`.
  - `test_only_what_was_changed_is_stored`: changing one threshold stores one threshold.
  - `test_a_default_typed_by_hand_is_stored`: `.env` says 9, `change(..., 15)` → 15 in force.
  - `test_reset_goes_back_to_the_source_below`: `.env` 9, saved 10, `reset` → 9, and the key is gone. Resetting the
    last threshold removes the empty `thresholds` too. Resetting what is not saved changes nothing.
  - `test_a_refused_change_leaves_the_file_alone`, parametrized: 51 years; `generate_at` 0.5; a relative folder; a
    folder that is a file; a folder under a `0o500` one; a failing `write_text_atomic` → raises, bytes identical.
  - `test_a_broken_file_is_not_overwritten`: the file becomes `"{"` after loading → `BadSettings`, still `"{"`.
  - `test_another_windows_change_survives`: the file gains `{"max_revisions": 5}` after `current` was loaded, then
    `change("max_years_back", 10)` → both are there.
  - `test_the_folder_is_stored_as_typed`: `~/CVs` is stored with its tilde, and no folder is created.
  - `test_the_chosen_data_and_cache_folders_survive`: `current` loaded with both → the result has both.
  - `test_env_is_never_written`: `.env` bytes and mtime are the same after a change and a reset.

- [ ] **Step 2: Run** → fail. **Step 3: Implement. Step 4: Run** → pass.

- [ ] **Step 5: Commit** (after gate 2) `feat: change one setting safely`.

### Task 4: The screen

**Files:** Create `tui/settings_menu.py`, `tui/settings_screen.py`, `tests/test_settings_menu.py`,
`tests/test_tui_settings.py`. Modify `tui/dashboard.py` (`s`, and `s settings` in `KEY_HELP`).

**Interfaces:**
- Consumes: Task 3's functions.
- Produces, in `settings_menu.py` (no widgets, no disk):
  - `@dataclass(frozen=True) class Item`: `name: str`, `label: str`, `help: str`, `common: str`, `rewrites: bool`
    (true for `max_years_back`, `max_positions`, `min_projects`).
  - `ITEMS: tuple[Item, ...]` — one per `OFFERED`, in order. Help lines and common values verbatim from the spec's
    two tables.
  - `shown_value(name: str, value: object) -> str` — `80%` for coverage, `~/…` for a folder (`home.shown`).
  - `parse(name: str, text: str) -> object` — raises `ValueError` with the sentence to show.
  - `accepts(name: str) -> str` — `"1 to 50"`, `"0% to 100%"`, read from the fields' own `ge`/`le`, so the text
    cannot disagree with the check.
- Produces: `SettingsScreen(Screen[None])` with `__init__(self, settings: Settings)`, and
  `class SettingsChanged(Message)` with `.settings: Settings`, posted to the app after each save or reset.

- [ ] **Step 1: Write the failing menu tests:**
  - `test_every_offered_setting_has_a_row`: names of `ITEMS` equal `OFFERED`; no empty help or common value.
  - `test_percentages`: `parse("thresholds.generate_at", "75") == 0.75`, also `"75%"` and `" 75 % "`; `shown_value`
    gives back `75%`; 0.755 shows as `75.5%`.
  - `test_a_fraction_is_refused_for_a_percentage`: `"0.8"` → `ValueError`, "write 80 for 80%". `"0"` and `"1"` pass.
  - `test_a_number_out_of_range_says_the_range`: `parse("max_positions", "8")` → contains "1 to 7"; also `"x"`,
    `""`, `"2.5"`.
  - `test_a_dragged_path_is_cleaned`: `/Users/dana/My\ CVs`, `'/Users/dana/My CVs'` and the same with a trailing
    space → `/Users/dana/My CVs`. `/Users/dana/Dana's CVs` is untouched. Use `shlex.split` only when the text holds
    a backslash or starts with a quote, and only if it gives one part.

- [ ] **Step 2: Write the failing screen tests** with `dashboard_fixtures.Harness` and the pilot. Rows are read
  through `screen.row_text(name) -> str` and the help through `screen.help_text() -> str`:
  - `test_s_opens_settings_and_esc_returns`.
  - `test_an_edit_is_saved`: to "Years back", `enter`, clear, `10`, `enter` → file has 10, row shows `10` and `changed`.
  - `test_a_refused_value_stays_in_the_field`: `99` → the field is still open with `99`, the reason shown, no file.
  - `test_esc_in_a_field_cancels_only_the_edit`: the old value is back and the screen is still open.
  - `test_enter_switches_the_mode`: `deep` → `quick`, saved, no field opened.
  - `test_d_goes_back_to_the_default`: the key leaves the file, and `changed` leaves the row.
  - `test_a_row_set_by_the_environment_is_locked`: `MAX_POSITIONS=5` → the row says "set by MAX_POSITIONS"; `enter`
    and `d` open and save nothing, and say why. For a threshold the name is `THRESHOLDS`.
  - `test_a_row_from_the_env_file_says_so`: `.env` in the row's note.
  - `test_keys_typed_into_a_field_are_text`: in the folder field, `j`, `k`, `d`, `s` are typed, and the row is unmoved.
  - `test_the_help_follows_the_cursor`: range, default and common values of the selected row; the "may be written
    again, which uses your Claude subscription" line on the three `rewrites` rows and on no other.
  - `test_a_folder_outside_the_home_warns`: the help adds that it may be synced or readable by other accounts.
  - `test_a_failed_save_says_so`: `write_saved` raising `OSError` → a notice, and the row keeps the old value.
  - `test_a_path_with_brackets_is_shown_as_typed`: `/tmp/[b]CVs` appears whole in the row.

- [ ] **Step 3: Run** → fail.

- [ ] **Step 4: Implement.** Title `settings · shared by all profiles`; a blank line before the three thresholds; keys
  `enter change   d back to default   esc close`. One row widget holds a label, a value, a hidden `Input` and a note;
  editing hides the value and focuses the `Input`. While a field is open, up and down do nothing. Rows scroll, so a
  24-line terminal reaches the last one. Saving runs on the UI thread: it is one small file. Text from the user goes
  through `rich.markup.escape` and `theme.styled`. Generous spacing, as on the review screen.

- [ ] **Step 5: Run the full check** → pass.

- [ ] **Step 6: Show gate 2.** In a scratch home, `tui --profile dana-levi --fake --top-k 5`: a screenshot of the
  screen, of a refusal and of a locked row, and the file after two edits. Say plainly that a running app does not use
  new values until gate 3. **Stop and wait.**

- [ ] **Step 7: Commit** `feat: the settings screen`.

---

# Gate 3 — in the running app

### Task 5: The next posting uses the new values

**Files:** Create `tests/test_tui_settings_live.py`. Modify `tui/session.py`, `tui/app.py`, `tui/queue.py`,
`tui/reviser.py`, `tui/dashboard.py`, `tui/paste.py`.

**Interfaces:**
- Consumes: `SettingsChanged`, `Deps.limits`, `output_dir`.
- Produces:
  - `session.retuned(session: Session, settings: Settings) -> Session` — replaces `settings`, `out_dir` and, inside
    `deps`, only `thresholds` and `limits`. Every other object is the same one, so nothing is reloaded or embedded.
  - `QueueRunner.use(session: Session) -> None`, `Reviser.use(...)`, `DashboardScreen.use(...)`.
  - `PasteScreen(initial: Pasted | None = None, *, default_mode: Mode = Mode.DEEP)`.

- [ ] **Step 1: Write the failing tests** (`Held` and `Recorder` from `dashboard_fixtures`):
  - `test_the_next_posting_uses_the_new_threshold`: two queued postings; while the first is held, save a `min_score` of
    100 → the first ends `READY`, the second `DOESNT_FIT`.
  - `test_a_running_posting_keeps_its_output_folder`: quick mode, held; change the folder; release → its PDF is in the
    old folder, and the next one's is in `<new>/dana-levi/`.
  - `test_the_revision_limit_changes_at_once`: save `max_revisions` 1 → the second revision is refused, "at most 1".
  - `test_an_export_from_review_uses_the_new_folder`, and a row exported earlier still opens its old path with `o`.
  - `test_the_paste_box_opens_in_the_default_mode`: `quick` saved → the box and the job are quick; `e` on a deep
    posting still shows deep, and a posting already waiting keeps its mode.
  - `test_nothing_is_reloaded`: `retuned(...)` has the same `deps.store`, `deps.embedder`, `deps.cvs`, `evidence`,
    `profile` and `top_k` objects.

- [ ] **Step 2: Run** → fail.

- [ ] **Step 3: Implement.** `LazyApplyApp.on_settings_changed` builds one new session and gives it to the queue, the
  reviser and the dashboard. If `output_dir` raises `HomeError`, it notifies and keeps the old session. In `_run_one`
  and `_revise`, read `self._session` once into a local first: the UI thread may replace it between two arguments.

- [ ] **Step 4: Run** → pass. **Step 5: Commit** (after gate 3) `feat: use changed settings from the next posting`.

### Task 6: Try a posting that did not fit again

**Files:** Modify `jobs/states.py`, `tui/queue.py`, `tui/dashboard.py`, `tui/fit_result.py`,
`tests/test_jobs_states.py`, `tests/test_tui_fit_result.py`.

**Interfaces:** `TRANSITIONS[DOESNT_FIT] = {QUEUED}`. `QueueRunner.retry` accepts `FAILED` and `DOESNT_FIT`, and also
clears `verdict`, `gaps` and `matches`. `FitResultScreen(session, job, queue: QueueRunner)`.

- [ ] **Step 1: Write the failing tests:**
  - `SPEC_ARROWS` gains `(DOESNT_FIT, QUEUED)`.
  - `test_a_lower_threshold_lets_a_refused_posting_through`: a borderline posting; lower `generate_at` and `min_score`
    through the screen; `r` on its row → `READY`, with the evaluator called once in total.
  - `test_r_on_the_fit_result_retries_and_goes_back`.
  - `test_a_retried_posting_drops_its_old_verdict`: while queued, the job has no verdict, gaps or matches, and keeps
    its title and link.
  - `r` on a ready posting still refuses, with the notice "only a posting that failed or did not fit can be retried".

- [ ] **Step 2: Run** → fail. **Step 3: Implement**, and correct the two docstrings that say `doesnt_fit` is final
  because the verdict would be the same: it was, while the thresholds could not change. Add `r try again` to the fit
  result's keys. **Step 4: Run** → pass.

- [ ] **Step 5: Commit** (after gate 3) `feat: retry a posting that did not fit`.

### Task 7: Documents and the last look

**Files:** `README.md`, `docs/images/tui-dashboard.png`, `docs/how-it-works.md`, `CLAUDE.md`,
`.claude/rules/data-privacy.md`, `cli/cv.py` and `cli/revise.py` (the `--out-dir` help text).

- [ ] **Step 1: Update.**
  - README: one line on `s`, staying under 230 lines; a new dashboard screenshot from `data/example`, which also adds
    the profile id missing from the current one.
  - `how-it-works.md`: `settings.json` in the home folder tree, and the order in which values win.
  - `CLAUDE.md`: the new modules in Structure, `r` and settings in the `jobs/` and `tui/` lines, a roadmap line.
  - `data-privacy.md`: finished CVs go to the output folder the owner chose, which may be outside the home.
  - `--out-dir` help: "Default: the output folder from settings, then <profile>/".
- [ ] **Step 2: Run the full check**, then the workflow's rendered-CV command, and open the PDF.
- [ ] **Step 3: By hand, in a scratch home:** change the output folder with a posting running, then retry one that did
  not fit. Run `lazyapply plan` in a second terminal and see the same values.
- [ ] **Step 4: Show gate 3. Stop and wait.**
- [ ] **Step 5: Commit** `docs: settings screen`, then a review of the whole branch, then push and open the PR when the
  owner says so. The PR body follows `.claude/rules/workflow.md`.
