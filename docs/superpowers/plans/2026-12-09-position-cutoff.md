# Position Cutoff Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Drop employment positions that are older than the newest 7, or that ended more than 15 years ago, from the CV plan, before the quota runs.

**Architecture:** A new pure stage, `compose/cutoff.py::apply_cutoff`. It takes a `SelectionPlan` and returns it with old employment positions removed and the cuts recorded on `SelectionPlan.cut`. It runs between `build_plan` and `apply_quota` in `pipeline.plan_for` and in `nodes.select`. `now` is read from the clock only in the CLI and passed down as a `YearMonth` string.

**Tech Stack:** Python 3.12, pydantic v2 (frozen), typer, pytest.

**Spec:** `docs/superpowers/specs/2026-12-09-position-cutoff-design.md`

## Global Constraints

- `MAX_POSITIONS = 7` and `MAX_YEARS_BACK = 15` are module constants in `config.py`, each with a docstring giving its reason.
- Only `EvidenceKind.EMPLOYMENT` positions are cut. Projects pass through unchanged.
- `end == "present"` never ages out. The newest employment position is always kept.
- A job that ended exactly `MAX_YEARS_BACK` years before `now`, to the month, is kept. One month more and it is dropped.
- Cuts come only from the oldest end of the newest-first order.
- A strong must-have match does not save a position.
- No `PROMPT_VERSION` or `TEMPLATE_VERSION` bump. `SelectionPlan.cut` is not part of `plan_key`.
- No clock read inside `compose/`. `now` is always a parameter.
- Repo rules apply: `from __future__ import annotations`, frozen models, a blank line before `return`, no logic inline in a `return`, and every test docstring names the wrong implementation it catches.
- **Workflow:** every task ends at a review gate. Stop, show the result, and wait for the owner's word. Commit only after approval. Stage files one by one, never `git add -A`, and never push without approval.
- Use only `data/example`. Never read `data/michael`.

## Review Focus

1. **Two jobs with the same end month.** The order must be decided by start date and must not depend on dict order. This could otherwise flip from run to run and change `plan_key`. Pinned in Task 1 (`test_equal_end_dates_order_by_start`).
2. **Overlapping jobs**, where an old long-running job ends after a newer one started. Both rules read end dates only, so there is still no gap. Pinned in Task 1 (`test_cut_positions_are_always_the_oldest_ends`).
3. **`select` rebuilding a plan with no `now` in state** must raise `KeyError`. It must never fall back to the clock silently. Pinned in Task 2 (`test_select_reads_now_from_state`).
4. **`lazyapply plan` and `cv` printing different keys** for the same posting, which is the existing bug. Pinned in Task 3 (`test_plan_prints_the_key_cv_uses`).
5. **A CV with 7 or fewer recent jobs is unchanged.** `apply_cutoff` returns an equal plan with `cut == ()`, so stored CVs are reused. Pinned in Task 1 (`test_a_short_recent_career_is_untouched`).

---

### Task 1: The cutoff, as a pure function

**Files:**
- Modify: `core/src/lazyapply_core/config.py` (add the two constants after `DEFAULT_REQUEST_TIMEOUT_S`)
- Modify: `core/src/lazyapply_core/domain/plan.py` (add `CutReason`, `PositionCut`, and `SelectionPlan.cut`)
- Modify: `core/src/lazyapply_core/domain/__init__.py` (export both new types)
- Create: `core/src/lazyapply_core/compose/cutoff.py`
- Modify: `core/tests/conftest.py` (`career` fixture, `NOW = "2026-12"`)
- Test: `core/tests/test_compose_cutoff.py`

**Interfaces:**
- Produces:
  - `class CutReason(StrEnum)`: `TOO_MANY = "too_many"`, `TOO_OLD = "too_old"`
  - `class PositionCut(BaseModel)` (frozen): `position_id: str`, `label: str`, `period: str`, `reason: CutReason`, `lost_must_haves: tuple[str, ...] = ()`
  - `SelectionPlan.cut: tuple[PositionCut, ...] = ()`, with a docstring saying what was left off the page and why. It is shown to the user and is not part of `plan_key`.
  - `apply_cutoff(plan: SelectionPlan, *, profile: Profile, role: Role, now: str, max_positions: int = MAX_POSITIONS, max_years_back: int = MAX_YEARS_BACK) -> SelectionPlan`

**Test fixtures:** these are built through real code. Add a fixture factory `career` to
`conftest.py`, so Task 2 can reuse it. It returns
`make(jobs: list[tuple[str, str, str]]) -> dict[str, Any]`. Each `(company, start, end)` becomes:
- one employment evidence markdown string in the front-matter shape of `data/example/evidence/northwind.md`, parsed with `parse_evidence(text, source_file=f"evidence/{slug}.md")`, and
- one `Position` appended to `profile.positions` with `model_copy`.

It returns the `fit_fixtures_weak` dict extended with these. `build_plan(**career(jobs))` then gives every job a history entry, and that plan is the input to `apply_cutoff`. `NOW` comes from `conftest`, imported by bare module name.

- [ ] **Step 1: Write the failing tests** in `test_compose_cutoff.py`. Each test asserts the following:
  - `test_more_than_max_positions_drops_the_oldest`: 9 recent jobs, so the 2 with the earliest end dates are cut with `CutReason.TOO_MANY` and the 7 kept are the 7 newest.
  - `test_a_job_ended_over_the_limit_is_dropped`: an end date of `"2011-11"` with `now="2026-12"` is cut, `TOO_OLD`.
  - `test_the_boundary_month_is_kept`: `"2011-12"` with `now="2026-12"` is kept.
  - `test_present_never_ages_out`: `now="2099-01"`. A `"present"` job is kept, and the example's Orchid Labs (`2022-02`) is cut.
  - `test_the_newest_is_always_kept`: every job ended before 1990, so exactly one is kept, the latest-ending one.
  - `test_projects_pass_through`: `fit_fixtures_strong` with `now="2099-01"`. Every `PROJECT` position in the input is in the output, unchanged.
  - `test_kept_positions_keep_their_order`: the output positions are a subsequence of the input positions.
  - `test_cut_positions_are_always_the_oldest_ends`: a mix of overlapping jobs and both rules at once. Every kept job's end date is ≥ every cut job's end date.
  - `test_equal_end_dates_order_by_start`: 8 jobs, the two oldest sharing an end month. The one with the earlier start is cut, and the result is the same with the input reversed.
  - `test_a_strong_must_have_match_does_not_save_a_job`: `fit_fixtures_strong`, `build_plan`, `now="2099-01"`. Orchid Labs is cut although it carries must-have entries.
  - `test_a_lost_must_have_is_named`: the same setup. `cut[0].lost_must_haves` equals the must-have ids among Orchid's entries that no kept position carries. First assert that this set is non-empty; if the fixture makes it empty, add a must-have hit to the test's report and say so in the docstring.
  - `test_a_short_recent_career_is_untouched`: `fit_fixtures_strong` with `NOW`. The output `== plan` and `cut == ()`.

  Docstring examples, in the house style:
  - boundary: "Catches `>=` where `>` belongs, which cuts a job on the very month it turns fifteen."
  - order: "Catches sorting by dict order or by `period` text, which makes the cut, and so `plan_key`, depend on how the plan happened to be grouped."

- [ ] **Step 2: Run the tests and watch them fail for the right reason**

  Run: `cd core && uv run pytest tests/test_compose_cutoff.py -v`
  Expected: an ImportError on `lazyapply_core.compose.cutoff` (not a fixture error).

- [ ] **Step 3: Implement.** Add the constants to `config.py`:
  - `MAX_POSITIONS = 7`, docstring: the largest employment count `quota.py` measured on one page.
  - `MAX_YEARS_BACK = 15`, docstring: past this, a job shows continuity that newer jobs already show.

  Add the domain types. Then write `cutoff.py`, whose module docstring argues the design: why it is cut here and not inside `build_plan` or on the profile, and the 13-job failure. The algorithm:

  ```python
  dates = {slugify(p.company): p for p in profile.positions}
  jobs = sorted(employment positions,
                key=lambda pp: (_end_key(dates[pp.position_id].end), dates[pp.position_id].start),
                reverse=True)                      # newest first; "present" -> "9999-12"
  for index, job in enumerate(jobs):
      if index == 0: keep
      elif _too_old(end, now, max_years_back): cut TOO_OLD   # checked first: true regardless of other jobs
      elif index >= max_positions: cut TOO_MANY
      else: keep
  ```

  `_too_old` compares month counts: `_months(now) - _months(end) > max_years_back * 12`. Both conditions only hold further down the sorted order, so the cut is always a run from the old end. Say so in a comment. `lost_must_haves` is the set of `MUST_HAVE` requirement ids (looked up through `role.requirements`) in the cut position's entries, minus the ids in any kept position's entries, sorted. Return `plan.model_copy(update={"positions": kept_in_input_order, "cut": cuts})`.

- [ ] **Step 4: Run the tests**

  Run: `cd core && uv run pytest tests/test_compose_cutoff.py -v`
  Expected: all PASS.

- [ ] **Step 5: Gate.** Run `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`, show the diff and the test output, and wait for approval. Commit after approval: `feat(compose): cut employment positions by count and age`.

---

### Task 2: Wire it in before the quota, with `now` injected

**Files:**
- Modify: `core/src/lazyapply_core/compose/pipeline.py`. `plan_for` and `compose_cv` each gain a required keyword-only `now: str`. `plan_for` becomes `build_plan` → `apply_cutoff` → `apply_quota` (the quota is applied to the cut plan's positions). `compose_cv` passes `now` to `plan_for` and puts it in the graph state.
- Modify: `core/src/lazyapply_core/compose/nodes.py`. Add `now: str` to `ComposeState`'s caller-set keys. `select` reads `state["now"]` and runs the same three stages. Update its docstring.
- Modify: `core/src/lazyapply_core/cli/_shared.py`. Add `current_month() -> str` (`datetime.now(UTC).strftime("%Y-%m")`). This is the only clock read for this feature.
- Modify: `core/src/lazyapply_core/cli/cv.py` (`_cv_run` passes `now=current_month()`), `core/src/lazyapply_core/evals/cv.py` (`evaluate_cv`/`run_cv_evals` take `now` and pass it on), and `core/src/lazyapply_core/cli/_eval_cv.py` (passes `current_month()`).
- Test: `core/tests/test_pipeline.py` and `core/tests/test_compose_nodes.py`. Every existing call site in `test_compose_repair.py`, `test_compose_graph.py`, `test_cache_savings.py`, `test_compose_cache.py` and `test_compose_nodes.py` gets `now=NOW`. `NOW` comes from `conftest` (Task 1). In `test_compose_repair.py`, add it inside `inputs()`.

**Interfaces:**
- Consumes: `apply_cutoff` from Task 1.
- Produces: `plan_for(*, report, role, profile, evidence, now: str, opening: str = "") -> SelectionPlan`, `compose_cv(..., now: str, ...)`, `ComposeState["now"]`, and `cli._shared.current_month() -> str`.

- [ ] **Step 1: Write the failing tests**
  - `test_pipeline.py::test_plan_for_cuts_before_the_quota`: a 9-job career from the `career` fixture (Task 1). `plan_for(now=NOW)` has 7 employment positions, and the newest position has `BULLETS_BY_RECENCY[0]`'s ceiling applied to the *kept* set. Docstring: "Catches running the quota first, which ranks the ceilings across jobs that are then removed, leaving the 7th job's ceiling computed for a 9th."
  - `test_compose_nodes.py::test_select_reads_now_from_state`: `select` without `"now"` and without `"plan"` raises `KeyError`. With `now="2099-01"` the plan has the cut applied. Docstring: "Catches a fallback to the clock, which makes the graph's plan differ from the one `plan_for` priced."

- [ ] **Step 2: Run them and watch them fail**

  Run: `cd core && uv run pytest tests/test_pipeline.py tests/test_compose_nodes.py -v`
  Expected: `TypeError: plan_for() got an unexpected keyword argument 'now'`, and the select test failing on an uncut plan.

- [ ] **Step 3: Implement the signatures above and update every call site.** Update the `plan_for` docstring to read "grouped, cut to recent jobs, then cut to the page". Update the `select` docstring for the three stages.

- [ ] **Step 4: Run the full suite**

  Run: `cd core && uv run pytest`
  Expected: all PASS, with no other test changed except to add `now`.

- [ ] **Step 5: Gate.** Run the full check suite and wait for approval. Commit after approval: `feat(compose): apply the position cutoff before the quota`.

---

### Task 3: `lazyapply plan` shows the plan `cv` uses, and what was cut

**Files:**
- Modify: `core/src/lazyapply_core/cli/cv.py`, the `plan` command. Replace bare `build_plan(...)` with `plan_for(..., evidence={ev.evidence_id: ev for ev in evidence}, now=current_month(), opening=opening)`. After the positions, print one line per `selection.cut`, then one note per lost must-have:

  ```
  cut   Acme Corp  (2004 - 2009)  ended over 15 years ago
  cut   Beta Ltd   (2010 - 2012)  beyond the newest 7 jobs
        must-have legacy_cobol is now covered by no job on the page
  ```

  The reason text comes from a dict keyed by `CutReason` in `cv.py`, formatted from `MAX_YEARS_BACK` and `MAX_POSITIONS`. It is not prompt text.
- Test: `core/tests/test_cli_cv.py`

**Interfaces:**
- Consumes: `plan_for(..., now)`, `current_month()` (Task 2), `PositionCut` and `CutReason` (Task 1).

- [ ] **Step 1: Write the failing tests.** Use the existing `test_cli_cv.py` runner pattern with `--fake --in-memory --data-dir ../data/example`.
  - `test_plan_prints_the_key_cv_uses`: the `plan_key` printed by `plan` equals `compute_plan_key(plan_for(...))` for the same inputs. Docstring: "Catches `plan` building its own unquota'd plan, the bug this fixes: it printed a key no `cv` run would ever look up."
  - `test_plan_lists_cut_positions_with_their_reason`: monkeypatch `cli.cv.current_month` to `"2099-01"`. The output contains `cut` and `Orchid Labs` and `ended over 15 years ago`. Docstring: "Catches a cut the user cannot see, which reads as a job silently missing from their CV."

- [ ] **Step 2: Run them and watch them fail**

  Run: `cd core && uv run pytest tests/test_cli_cv.py -v -k "plan_prints or plan_lists"`
  Expected: the key mismatch, and no `cut` line.

- [ ] **Step 3: Implement as described above.**

- [ ] **Step 4: Run the tests.** All PASS.

- [ ] **Step 5: Gate.** Run the full check suite, then run `uv run lazyapply plan ../data/example/roles/strong-match.txt --fake --in-memory --data-dir ../data/example` and show the output (no cut lines today). Wait for approval, then commit: `fix(cli): plan shows the quota'd plan cv uses, and its cuts`.

---

### Task 4: Docs, the rendered example, and a demonstration

**Files:**
- Modify: `core/src/lazyapply_core/compose/quota.py` (the module docstring and the `MAX_TOTAL_BULLETS` docstring: there are now never more than `MAX_POSITIONS` jobs, so "Above seven positions…" refers to projects only)
- Modify: `core/src/lazyapply_core/compose/history.py` (docstring: every *recent* job gets a line; the cutoff decides what counts as recent)
- Check: `README.md`, `CLAUDE.md` (add `cutoff` to the `compose/` pipeline line: plan -> cutoff -> quota -> …), and `.claude/rules/`

- [ ] **Step 1: Update the docstrings and the `CLAUDE.md` line.** README: check whether it describes the compose stages. Edit it only if a stage list there is now wrong.
- [ ] **Step 2: Run the full suite.** `cd core && uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`. Expected: clean.
- [ ] **Step 3: Render the example.** Run `uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --in-memory --top-k 5 --data-dir ../data/example --out /tmp/check.pdf` and open it. Expected: one page, Northwind and Orchid both present, the same as on `main`.
- [ ] **Step 4: Demonstrate a cut.** Copy `data/example` to `/private/tmp/claude-501/s/158519149285/scratchpad/long-career/` and add 8 fictional older jobs (1998–2014) to its `profile.json` and `evidence/`. Run `plan --fake --in-memory --data-dir <that>` and `cv` on it. Expected: the `cut` lines in `plan`, and a one-page PDF with at most 7 jobs. The repo's `data/example` is not changed.
- [ ] **Step 5: Final gate.** Show the PDFs and the `plan` output. After approval, commit the docs (`docs: describe the position cutoff`), push, and open the PR with a `README:` line and a `.claude:` line. Never merge.
