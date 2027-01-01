# Claude models on the Settings tab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Choose `haiku`, `sonnet` or `opus` for each of the four Claude jobs on the Settings tab, on both
backends, with a clear way on when a model is gone.

**Architecture:** One module, `models.py`, holds the four jobs and the table from word to version. Settings keep
the word; the four builders resolve it to an exact name. All four Claude modules make their call through one
function, `llm.ask`, which adds what a model needs and turns "model not found" into one error that names the
setting. The TUI swaps the four stages when a model changes and keeps the client, the store and the evidence.

**Tech Stack:** Python 3.12, pydantic v2, Textual, pytest. `anthropic` 2.10.0, `claude` 2.1.358.

**Spec:** `docs/superpowers/specs/2026-12-31-model-settings-design.md`. Read both.

## Global Constraints

- From `core/`, before every commit: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`. Split the suite by file into parallel runs, never reduce it.
- Commit only after the owner's word at a gate, on `feat/model-settings`, staged file by file. Start no slice before it.
- Slices 1 and 2 change no default: `opus` is `claude-opus-5`, `sonnet` is `claude-sonnet-5`, `haiku` is `claude-haiku-4-5`.
- The app never switches to a model the owner did not choose.
- No test touches the network, a key or the real home. Do not read or edit `.env` or `.env.example`: both are denied to Claude here.
- Error text never repeats a refused setting's value.
- `domain/`, `llm/`, `jobs/` and `service/` import nothing from `tui/`.
- Every module: `from __future__ import annotations` and a docstring with the design argument. Every test docstring names the wrong implementation it would catch.

## Decided while planning (owner: correct any of these)

1. **An exact name counts as its family for postings already read.** `claude-opus-5-6` in `.env` reuses what
   `opus` read, by the spec's rule that a new version does not read every posting again.
2. **"No price" and the missing cached tokens are fixed in slice 1, not 3.** An exact name from `.env` breaks CV
   writing today, because the cost estimate raises.
3. **`--max-spend` with a model that has no price refuses the CV** in one sentence. A limit that cannot be checked
   must not be passed over.
4. **An open polish screen gets the new model too,** for its next draft. Otherwise its retry would keep asking the
   model that is gone.
5. **Changing any of the four models wakes a queue that waits for one.** If it was the wrong row, the queue pauses
   again with the same sentence, which names the right one.
6. **The two models for reading are compared by eye, on the two example postings.** The golden set labels
   requirements by the ids Opus 5 gave them, so its scores cannot judge another reader.

## Review Focus

1. The owner picks a new model while the posting that will fail on the old one is still running: the queue goes on with the new one, and does not pause on a problem already solved. (Task 4)
2. A model is gone during a polish: after the change on Settings, the next draft on the still open screen uses the new one. (Task 3)
3. The queue was paused by hand, or by the usage limit: changing a model does not start it. (Task 4)
4. A key or `MODEL_BACKEND` was edited in `.env` while the app runs, then a model is changed: the app keeps the backend and key it started with, as the key panel says. (Task 3)
5. `sonnet ` or `Sonnet` typed by hand into `settings.json` or `.env` works; `gpt-5` is refused without being repeated. (Task 1)

## Files

| File | Its part |
|---|---|
| `models.py` (new) | the jobs, the table, `resolve`, `reading_tag`, and from slice 3 what each version needs |
| `llm/asking.py` (new) | `ask`: the one call to `messages.parse` |
| `llm/base.py`, `llm/claude_code.py` | the error types; 404, cached tokens, effort |
| `config.py`, `settings_file.py` | the four fields take a word; the file may hold them |
| `retrieve/`, `evaluate/`, `compose/`, `polish/` | builders resolve, clients call `ask` |
| `service/deps.py`, `tui/session.py`, `tui/app.py` | swap the stages |
| `jobs/run.py`, `tui/queue.py` | pause for a missing model |
| `telemetry/`, `cli/cost.py`, `compose/estimate.py`, `compose/pipeline.py` | "no price" |
| `tui/settings_menu.py`, `tui/settings_screen.py` | the rows |

All paths below are under `core/src/lazyapply_core/`, tests under `core/tests/`.

---

## Slice 1: the words and the plumbing

### Task 1: Words, versions and the four settings

**Files:** Create `models.py`, `tests/test_models.py`. Modify `config.py`, the four `build_*` functions,
`cli/cv.py:222`, `cli/eval.py:156,196`, `tests/test_claude_polisher.py:87-93`, `tests/test_service_plan.py`.

**Interfaces, produces:**

```python
class ModelJob(StrEnum):            # the value is the Settings field
    READ = "extraction_model"
    JUDGE = "judgment_model"
    WRITE = "composition_model"
    POLISH = "polish_model"

LABELS: Mapping[ModelJob, str]      # "Read a posting", "Judge the fit", "Write and edit the CV", "Polish a story"
VERSIONS: Mapping[str, str]         # in the order the row steps through: haiku, sonnet, opus
def accepted(text: str) -> str      # the cleaned value; ValueError otherwise
def resolve(value: str) -> str      # exact name; one already exact is returned as it is
def chosen(settings: Settings) -> dict[ModelJob, str]   # the four values as set, for comparing; import Settings under TYPE_CHECKING
```

`accepted` strips, lowers, and takes a word or a match of `claude-[a-z0-9][a-z0-9.\-]*`. Its refusal is
`use haiku, sonnet or opus, or a full name that starts with claude-`.

- [ ] **Step 1: Failing tests**

```python
@pytest.mark.parametrize("text", ["sonnet", " Sonnet ", "SONNET\n"])
def test_a_word_is_read_whatever_its_case_and_spaces(text): assert accepted(text) == "sonnet"

@pytest.mark.parametrize("text", ["", "gpt-5", "claude", "claude-", "claude-opus-5 --tools x"])
def test_anything_else_is_refused_without_being_repeated(text):
    # raises ValueError with the sentence above, and text.strip() is not in it when not empty

def test_an_exact_name_is_kept(): assert resolve("claude-opus-9") == "claude-opus-9"
def test_the_defaults_are_the_models_shipped_before():
    # resolve() of the four defaults: claude-opus-5, claude-haiku-4-5, claude-haiku-4-5, claude-opus-5
def test_every_version_has_a_price():   # price_for(version) for each in VERSIONS.values()
def test_each_builder_sends_the_exact_name():
    # Settings with all four set to "sonnet", a stub client; each of the four stages sends model="claude-sonnet-5"
def test_plan_and_cv_agree_on_the_key_when_a_word_is_set():
    # the model_id cli/cv.py passes to plan_cv equals build_composer(settings).model_id
def test_a_bad_model_in_settings_json_names_the_setting_and_not_the_value()   # BadSettings
```

- [ ] **Step 2:** `uv run pytest tests/test_models.py -q`. Expected: import error for `lazyapply_core.models`.
- [ ] **Step 3: Implement.** The `Settings` defaults become `"opus"`, `"haiku"`, `"haiku"`, `"opus"`; one `field_validator` over the four calls `accepted`. Builders and the two CLI files call `resolve`. `CachingEvaluator` gets the exact name too. Update the field docstrings.
- [ ] **Step 4:** The new file, `test_claude_*`, `test_service_plan`, `test_cli_cv`, `test_cli_eval`, `test_settings_file` pass.

### Task 2: One call, and a model that is gone

**Files:** Create `llm/asking.py`, `tests/test_llm_asking.py`. Modify `llm/base.py`, `llm/claude_code.py`,
`llm/__init__.py`, the four `claude.py` stage modules, `tests/test_claude_code_client.py`.

**Interfaces, produces:**

```python
# llm/base.py
class ModelNotFound(ClaudeCodeError): ...        # what ClaudeCodeClient raises
class ModelUnavailable(Exception): ...           # what every stage error wraps, on both backends

# llm/asking.py, exported from llm
def ask(client: Any, *, job: ModelJob, model: str, max_tokens: int, system: str, prompt: str,
        output_format: type[BaseModel]) -> Any
```

- `ClaudeCodeClient` raises `ModelNotFound` on `api_error_status` 404 with `api_error_type` `not_found_error`, and does not retry.
- `ask` raises `ModelUnavailable` from `ModelNotFound`, or from any exception with `status_code == 404`; no import of `anthropic`. Everything else passes through untouched. Text, on one line:
  `Claude does not offer claude-opus-5 to you: it may be retired, or not in your plan. Choose another model for "Read a posting" on Settings (1), or update the app.`
- Each stage turns it into its own error with exactly that text, without the usual `claude-opus-5: ` in front, and `from exc`, so the chain can be searched. The polisher keeps its `ValidationError` branch first.
- `ClaudeCodeUsage.input_tokens` is the sum of `input_tokens`, `cache_creation_input_tokens` and `cache_read_input_tokens`.

- [ ] **Step 1: Failing tests**

```python
def test_a_missing_model_is_its_own_error_and_is_asked_for_once()
    # FakeRunner gives the recorded 404 body with max_retries=3: raises ModelNotFound, len(runner.calls) == 1
def test_another_404_is_not_a_missing_model()          # status 404, no api_error_type: plain ClaudeCodeError
def test_the_sdks_not_found_says_the_same()            # stub raising an exception with status_code 404
@pytest.mark.parametrize("stage", ["read", "judge", "write", "polish"])
def test_every_stage_names_its_own_setting(stage)      # str(error) is the sentence with that job's LABELS text
def test_other_failures_keep_the_model_in_front()      # "claude-opus-5: usage limit reached"
def test_tokens_in_the_prompt_cache_are_counted()      # 2 + 632 + 100 -> usage.input_tokens == 734
```

Extend `failed()` in `claude_code_fixtures.py` with `kind: str | None = None` for `api_error_type`.

- [ ] **Step 2:** Run; expected failures are missing names, and 2 instead of 734.
- [ ] **Step 3: Implement.** Existing request-shape tests must pass unchanged: `ask` sends the same five arguments as today.
- [ ] **Step 4:** `test_llm_asking`, `test_claude_code_client`, `test_claude_*`, `test_provider_clients`, `test_telemetry_wiring` pass.

### Task 3: A change reaches the running app

**Files:** Modify `service/deps.py`, `tui/session.py`, `tui/app.py` (`_hand_over`), `tui/profile/polish_screen.py`,
`tests/test_service_deps.py`, `tests/test_tui_settings_live.py`, `tests/test_tui_polish_flow.py`.

**Interfaces, produces:**

```python
# Deps gains:  client: Any | None    what answers model calls; None with the fakes
def with_models(deps: Deps, settings: Settings) -> Deps   # service/deps.py, exported from service
PolishScreen.use(self, session: Session) -> None          # the next draft uses session.deps
```

`build_deps` makes one client and hands it to all four builders. `with_models` replaces the four stages, built with
`deps.client` and `deps.run`; with fakes it returns `deps` itself. `retuned` calls it only when
`chosen(session.settings) != chosen(settings)`.

- [ ] **Step 1: Failing tests**

```python
def test_a_changed_model_reaches_the_next_session()
    # retuned(session, settings with composition_model="sonnet").deps.composer.model_id == "claude-sonnet-5"
def test_changing_a_model_reloads_nothing()     # store, embedder, client and evidence are the same objects (is)
def test_another_setting_keeps_the_stages()     # a new min_score: deps.composer is the same object
def test_a_backend_edited_meanwhile_is_not_picked_up()   # model_backend differs in the new settings: client is the same object
def test_an_open_polish_screen_asks_the_new_model()      # change polish_model with the screen open, ask again: the second call has the new model
def test_the_fakes_stay_the_fakes()
```

- [ ] **Step 2:** Run; the first fails with `claude-haiku-4-5`.
- [ ] **Step 3: Implement.** Rewrite the parts of the `session.py` docstrings that say only thresholds, limits and the folder are replaced.
- [ ] **Step 4:** The three files, `test_tui_reload*`, `test_tui_start` and `test_tui_key_panel` pass.

### Task 4: The queue waits for a model

**Files:** Modify `jobs/run.py`, `tui/queue.py`, `tui/app.py` (`on_settings_changed`), `tests/test_jobs_run.py`,
`tests/test_tui_queue_hold.py`, `tests/dashboard_fixtures.py`.

**Interfaces, produces:** `class ModelGone(Exception)` in `jobs/run.py`, raised by `run_job` when
`ModelUnavailable` is anywhere in the chain, with its text. `_usage_limit` becomes a search for either type.
`Recorder` takes `error: Exception` for what the failing runs raise, defaulting to today's usage limit.

`QueueRunner` on `ModelGone`: the posting goes back to `QUEUED`. If `chosen(self._session.settings)` already differs
from that of the session the posting ran on, the queue goes on. Otherwise `paused_reason` is the sentence and the
queue remembers that it waits for a model. `use(session)` clears such a pause when `chosen` changed; `pause` and
`resume` forget it. `on_settings_changed` already kicks the queue after handing the session over.

- [ ] **Step 1: Failing tests**

```python
def test_a_missing_model_is_not_a_failed_posting()          # run_job raises ModelGone, text unchanged
def test_the_queue_pauses_and_the_posting_waits()           # two postings: both QUEUED, one start, banner_text() has the sentence
def test_choosing_another_model_starts_it_again()           # both READY with no key pressed
def test_a_model_chosen_while_the_posting_ran_does_not_pause()   # Held run, retune, then ModelGone: runs again, paused_reason is None
def test_another_setting_does_not_start_it()                # min_score changed: still paused
@pytest.mark.parametrize("why", ["by hand", "usage limit"])
def test_a_model_change_leaves_other_pauses_alone(why)
```

- [ ] **Step 2:** Run; the first fails because the job comes back `FAILED`.
- [ ] **Step 3: Implement**, and extend the list of pauses in the `queue.py` docstring.
- [ ] **Step 4:** Both files, `test_tui_dashboard`, `test_tui_job_controls` and `test_tui_settings_live` pass.

### Task 5: Postings already read

**Files:** Modify `models.py`, `retrieve/base.py`, `retrieve/claude.py`, `retrieve/fake.py`,
`retrieve/requirements.py`, `tests/test_requirements.py`, `data/example/cache/README.md`.

**Interfaces, produces:** `reading_tag(value: str) -> str` in `models.py`: the family in a word or exact name
(`claude-sonnet-5-6` gives `sonnet`; an unknown family gives the whole name), and `""` for `opus`. The `Extractor`
protocol gains the property `cache_tag: str`; fakes return `""`. The file is `<role_id>.json`, or
`<role_id>-<tag>.json` when there is a tag. `Role.role_id` does not change.

- [ ] **Step 1: Failing tests**

```python
def test_a_posting_read_by_opus_is_read_again_by_sonnet()     # two extractors, one cache: each called once
def test_going_back_costs_nothing()                           # opus, sonnet, opus: opus called once
def test_a_new_version_reuses_the_reading()                   # reading_tag("claude-opus-5-6") == reading_tag("opus") == ""
def test_the_committed_example_readings_are_found()           # real extractor with a stub that fails if called
```

- [ ] **Step 2:** Run; the first fails because Sonnet is never asked.
- [ ] **Step 3: Implement**, and say in the module docstring and the example README why `opus` has the plain name.
- [ ] **Step 4:** The file, `test_two_profiles`, `test_cli_cache_dir`, `test_service_fit` and `test_eval_*` pass.

### Task 6: A model with no price

**Files:** Modify `telemetry/base.py`, `telemetry/report.py`, `telemetry/jsonl.py`, `cli/cost.py`,
`compose/estimate.py`, `compose/pipeline.py`, `tests/test_cost_report.py`, `tests/test_telemetry.py`,
`tests/test_cli_cost.py`, `tests/test_compose_estimate.py`.

**Interfaces, produces:** `Usage.priced: bool`; `Usage.cost_usd` is `0.0` when it is false. `Group.unpriced_calls: int`
and `Summary.unpriced_calls: int`, requests only, no cache hits. `CostEstimate.worst_case_usd: float | None`.
`pricing.cost_usd` and `price_for` still raise. The log line holds `"cost_usd": null` for such a call.

- [ ] **Step 1: Failing tests**

```python
def test_recording_a_model_with_no_price_does_not_raise()
def test_the_report_says_no_price()
    # its row shows "no price" twice, not $0.0000, and the totals add
    # "1 call(s) with no known price, not in this total"
def test_a_cv_is_written_with_a_model_that_has_no_price()     # compose_cv with max_spend=None
def test_a_spend_limit_it_cannot_check_is_refused()
    # CompositionError: "no known price for claude-opus-9, so --max-spend cannot be checked"
```

`test_compose_estimate.TestUnknownModels` pinned a raise so that a spend limit could not be passed over. Change it to
expect `None`; the last test above now guards the limit.

- [ ] **Step 2:** Run; all fail with `UnknownModelError`.
- [ ] **Step 3: Implement**, and correct the `pricing.py` docstring, which says a missing price breaks the report on purpose.
- [ ] **Step 4:** The four files, `test_pricing`, `test_cache_savings` and `test_eval_cv` pass. Then the full checks.

**GATE 1.** Show: `COMPOSITION_MODEL=claude-opus-9-9` in the environment, one posting in the TUI on a scratch home with
a fake runner, the paused banner, then the change that starts it again; and `git diff --stat`. Wait for the word, then commit.

---

## Slice 2: the rows

### Task 7: Four rows on Settings

**Files:** Modify `settings_file.py`, `tui/settings_menu.py`, `tui/settings_screen.py`, `tests/test_settings_file.py`,
`tests/test_settings_menu.py`, `tests/test_tui_settings.py`, `README.md`, `CLAUDE.md`.

**Interfaces:** `OFFERED` gains the four names in `ModelJob` order after `max_revisions` (13 in all). `settings_menu`
gains `next_model(value: object) -> str`: the next word, `haiku` after `opus`, and `haiku` after an exact name.
Labels come from `models.LABELS`. `accepts` gives `haiku, sonnet or opus`.

Copy. Every model row's help ends with `Now: <exact name>.` after the default, and has the same common line:
`haiku light on usage · sonnet in between · opus the strongest, heaviest on usage`.

| Row | Help |
|---|---|
| Read a posting | `Lists what a posting asks for. A posting read again may get other requirements, and so another verdict.` |
| Judge the fit | `Compares each requirement with your stories. Another model may change verdicts.` |
| Write and edit the CV | `Writes the bullets and summary, and makes the changes you ask for on Review.` |
| Polish a story | `Turns your notes into the story's paragraph.` |

The first three have `rewrites=True`. That line ends `which uses your Claude subscription.`, or
`which is billed to your API key.` when `model_backend` is `api`, for every row that shows it.

- [ ] **Step 1: Failing tests**

```python
def test_enter_steps_through_the_models_and_saves()      # opus -> haiku -> sonnet -> opus in settings.json, no field opens
def test_the_help_names_the_version_in_use()             # "Now: claude-haiku-4-5." then "Now: claude-sonnet-5." after enter
def test_an_exact_name_from_env_is_shown_and_comes_back()
    # .env has COMPOSITION_MODEL=claude-opus-9: the row shows it and ".env"; enter -> haiku; d -> claude-opus-9
def test_opening_the_tab_does_not_save_an_exact_name()   # no settings.json after a visit
def test_a_model_from_the_environment_is_locked()
def test_the_warning_names_who_is_billed()               # both backends
def test_every_job_has_a_row()                           # ModelJob values are all in OFFERED
```

Change the count in `test_every_offered_name_is_a_setting` to 13.

- [ ] **Step 2:** Run; expected `KeyError` or a missing row.
- [ ] **Step 3: Implement.** The first model row gets the same top margin as the first threshold row. `action_change` handles these rows where it handles `default_mode`. Change "nine values" in the screen's docstring.
- [ ] **Step 4:** The three files, `test_tui_info`, `test_tui_settings_folder` and `test_tui_settings_live` pass.
- [ ] **Step 5: Look at it** at 100x40 and 80x24 on a scratch `LAZYAPPLY_HOME`, with `--fake`, every row reached by keys. Save an SVG screenshot of each size to the scratchpad for the gate.
- [ ] **Step 6: Docs.** README: the Settings sentence on line 94 names the models, and the "limits" section says how to use an exact name from `.env`. `CLAUDE.md`: `models.py` and `llm/asking.py` in the structure, "nine names" and "nine values" become thirteen, step 5½ of the roadmap. The README shows no picture of Settings; run `docs/images/build.py` only if a pictured screen changed.
- [ ] **Step 7:** Full checks.

**GATE 2.** Show the two screenshots and the README diff. Tell the owner that `.env.example` is closed to Claude, and
give the line to add if it lists the models. Wait for the word, then commit.

---

## Slice 3: newer versions

### Task 8: What the newer versions need

**Files:** Modify `models.py`, `llm/asking.py`, `llm/claude_code.py`, `telemetry/pricing.py`, `compose/estimate.py`,
and their tests.

**Interfaces, produces:** in `models.py`, `LOW_EFFORT: frozenset[str]`, the exact names asked for low effort:
`claude-opus-5-6`, `claude-sonnet-5-6`, `claude-haiku-5-5`. `THINKING_ROOM: int`, added to `max_tokens` for those names.
`def output_cap(model: str, answer: int) -> int`, used by `ask` and by `estimate`. `ask` passes
`output_config={"effort": "low"}` for those names and leaves the argument out for the rest. `ClaudeCodeClient` takes
`output_config: Mapping[str, str] | None = None` and turns it into `--effort low`.

Read the current thinking, effort and pricing pages first (`claude-api` skill, then the docs tools), and set `CHECKED`
for the new prices to the day they were read. `THINKING_ROOM` starts at 4,000; Task 9 measures it.

- [ ] **Step 1: Failing tests**

```python
def test_a_version_that_always_thinks_is_asked_for_low_effort()   # both backends: output_config, and --effort low in argv
def test_haiku_4_5_is_sent_no_effort()                            # the API refuses it there
def test_thinking_gets_its_own_room()                             # 2000 -> 6000 for claude-opus-5-6, 2000 for claude-haiku-4-5
def test_the_estimate_counts_that_room()                          # output_tokens == calls * output_cap(...)
def test_low_effort_names_have_prices()
```

- [ ] **Step 2-4:** Run and fail, implement, run and pass. `VERSIONS` still has the old three.

### Task 9: Old against new

No code. Uses the subscription and Voyage, on `data/example` only, with a scratch `--cache-dir` for each run, so
nothing real is touched. Models are set through the environment, which `eval` reads although it ignores `settings.json`.
Runs that do not depend on each other go at the same time, at most three, because Voyage allows three requests a minute.

- [ ] **Step 1: One call each** for `claude-haiku-5-5`, `claude-sonnet-5-6` and `claude-opus-5-6`: `lazyapply requirements` on `strong-match.txt`. Stop here if one fails.
- [ ] **Step 2: Judge.** `JUDGMENT_MODEL=<name> uv run lazyapply eval --data-dir ../data/example --cache-dir <scratch>` for Haiku 4.5, Haiku 5.5 and Sonnet 5.6. Twice each: one run cannot tell a difference from chance.
- [ ] **Step 3: Write.** `COMPOSITION_MODEL=<name> uv run lazyapply eval --cv --real ...` for the same three, then `lazyapply cv` on `strong-match.txt` with `--out` in the scratchpad for each. Open all three PDFs.
- [ ] **Step 4: Read.** `EXTRACTION_MODEL=<name> uv run lazyapply requirements` on both example postings, Opus 5 against Opus 5.6, side by side.
- [ ] **Step 5: Polish.** One example story with Opus 5 and Opus 5.6, through `polish_story` in a throwaway script in the scratchpad.
- [ ] **Step 6: Room and time.** From each run's `usage.jsonl`: the most output tokens in one call, and the slowest call. Set `THINKING_ROOM` so the largest answer uses at most half of its cap. If a call took over 30 s, raise it with the owner, since the timeout is 60 s.
- [ ] **Step 7: Write it down** in the spec, under a new heading "Measured", as one table: model, scores, output tokens, seconds, list price. Say what was not measured.

**GATE 3a.** Show the table, the three PDFs and the two readings. Recommend a version for each word and a default for
each job. Ask whether to test the API path, which costs real money and needs the owner's key. The owner decides.

### Task 10: The owner's choice

**Files:** Modify `models.py`, `config.py`, their tests, `README.md`, `docs/diagrams/build.py`, `CLAUDE.md`, the roadmap.

- [ ] **Step 1:** Change `VERSIONS`, and the defaults if chosen. Update `test_the_defaults_are_the_models_shipped_before` to the new names and rename it `test_the_defaults_are_the_ones_measured`.
- [ ] **Step 2:** Update the model names in the README table, its picture text, `CLAUDE.md` and the diagram source; run `python docs/diagrams/build.py` and look at the result. If the API path was not tested, the README says so.
- [ ] **Step 3:** Full checks, then the CV check from `workflow.md`, and open the PDF.

**GATE 3b.** Show the diff. After the word: commit, one fresh reviewer over the whole branch, push, PR. The PR says
that the first CV for a posting is written again after the update, because the exact name is in its key.
