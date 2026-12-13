# Service Layer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The fit check, the plan and the CV composition run from plain functions in `lazyapply_core/service/`, and `cli/fit.py` and `cli/cv.py` shrink to option tables, one service call and printing. Behaviour does not change.

**Architecture:** Three functions (`check_fit`, `plan_cv`, `generate_cv`) take the role as text, a loaded profile and evidence, and a `Deps` bundle of already-built collaborators (embedder, store, extractor, evaluator, composer, caches). They return domain types or small frozen dataclasses, never a path or a printed string. `build_deps` is the one place that turns `Settings` plus `fake`/`in_memory` flags into a `Deps`; the CLI calls it, a test or the future API can build `Deps` by hand. The proof of "no behaviour change" is the existing suite.

**Tech Stack:** Python 3.12, pydantic v2, typer, pytest, mypy strict. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-13-pre-api-design.md`, section 2. Slice 2 of 6. Slice 1 (profile scope) is merged.

## Global Constraints

- Branch `refactor/service-layer` cut from `origin/main`. Never commit to `main`. Stage files by name, never `git add -A` or `git add .`.
- "Behavior does not change. The proof is the existing suite passing untouched." Every existing test passes at the end of every task; the one allowed edit is named in Deviation 2.
- `service/` imports nothing from `cli/`, never prints, and never imports WeasyPrint at module scope.
- Offline suite, no network, no key. Every test docstring names the wrong implementation it would catch.
- Files ≤ ~200 lines of logic. No tunable number added; no dependency added.
- Only `data/example/` is used in tests, docs and output. Never read `data/michael*`.
- `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` passes from `core/` before asking to commit. Then render `cv ../data/example/roles/strong-match.txt --fake --in-memory --top-k 5 --data-dir ../data/example --out /tmp/check.pdf` and open it (the CV path is touched).
- Gate after each task is the owner's word; do not start the next task unasked.

## Deviations from the spec (raise at the gate)

1. **`revise_cv` and `render_cv` are not built here.** They have nothing to call until slices 3 and 4 add stored content and revisions; an unused function is dead code. They join `service/` in those slices.
2. **One existing test is edited.** `tests/test_cli_cv.py` imports the private `cli.cv._plan_inputs` to build a plan key. That helper is the duplicated pipeline this slice deletes, so the test calls `service.check_fit` instead. Same assertion, different door. This is the only test touched.
3. **Functions take a loaded `Profile` and evidence, not a profile id.** Where profiles live is Phase 3's decision (a database, not `data/<name>/`). The id is `profile.profile_id`, already required by slice 1. Loading from `Settings` stays in the CLI.
4. **`cli/_eval_cv.py` is not migrated.** It repeats the same wiring a third time, but it composes in a loop with a shared store and a different composer-vs-fit fake split. Moving it is a separate, riskier change; raise whether to do it as slice 2b.
5. **The font check and `--preview` stay in the CLI.** `assert_fonts_available` is a machine check and `--preview` renders placeholder prose, neither a pipeline step. WeasyPrint's lazy import therefore stays where it is.

## Review Focus

- Two commands in one process (`fit` then `plan`) with the shared in-memory store: ingest runs once, not twice (Task 1).
- Unknown employer in evidence: `plan_cv` raises `ValueError` and the CLI still prints one `error:` line, no traceback (Task 3).
- BORDERLINE or SKIP verdict: `plan_cv` makes no title call and no ranking call, and `generate_cv` raises `CompositionError` before any spend (Task 3, 4).
- `--max-spend` below the estimate: refused before the first composer call, nothing written (Task 4).
- A reused CV (second run, same plan key): `generate_cv` returns `reused=True` with a zero estimate, and the CLI still prints `, reused` (Task 4).
- Importing `lazyapply_core.service` must not import WeasyPrint (Task 4).

---

### Task 1: `Deps`, `build_deps` and `USER_ERRORS`

**Files:**
- Create: `core/src/lazyapply_core/service/__init__.py` (exports only)
- Create: `core/src/lazyapply_core/service/deps.py`
- Test: `core/tests/test_service_deps.py`

**Interfaces:**
- Produces, in `service/deps.py`:
  - `@dataclass(frozen=True) class Deps` with fields `embedder: CachedEmbedder`, `store: VectorStore`, `extractor: RoleExtractor`, `evaluator: Evaluator`, `composer: Composer`, `roles_cache: Path`, `bullets: BulletCache`, `cvs: CvStore`, `titles: TitleCache`, `ranks: ProjectRankCache`, `run: Run`. Use the real class names from `retrieve`, `evaluate` and `compose` `base.py`.
  - `build_deps(settings: Settings, *, fake: bool, in_memory: bool, run: Run) -> Deps`. Builds each collaborator exactly as `cli/fit.py::_pipeline` and `cli/cv.py::_compose` do today. When `in_memory` and the store holds no points for `profile_id_for(settings)`, runs `ingest` once.
  - `USER_ERRORS: tuple[type[Exception], ...]` = `(ParseError, ExtractionError, EmbeddingError, EvaluationError, CitationError, CompositionError, ValueError)`. Docstring: the failures that are a mistake for the user to fix; the CLI turns them into one `error:` line. The three hand-copied tuples in `fit.py` and `cv.py` collapse into this.

- [ ] **Step 1: Write failing tests.** `test_build_deps_with_fakes_needs_no_credentials` (fake + in-memory, no env keys, returns a `Deps` whose composer `model_id` is the fake's). `test_in_memory_ingest_runs_once_per_process` builds deps twice for the example profile and asserts `store.count(profile_id="dana-levi")` equals the evidence count, not double. Docstring: catches an ingest that runs on every `build_deps` and so re-embeds on each command. `test_user_errors_cover_every_exception_the_cli_catches_today` asserts the seven classes are members. Docstring: catches a tuple that drops one, which would turn a user mistake into a traceback.
- [ ] **Step 2: Run** `uv run pytest tests/test_service_deps.py -v`. Expected: FAIL with `ModuleNotFoundError: lazyapply_core.service`.
- [ ] **Step 3: Implement** `Deps`, `build_deps`, `USER_ERRORS`. Module docstring carries the argument: why construction sits in one function (three CLI commands and the eval each rebuilt it by hand) and why `Deps` holds built objects, not settings (so a test or the API injects fakes without flags). Use `store.count(profile_id=...)`, not the global count, for the in-memory ingest guard; for one profile the behaviour is identical.
- [ ] **Step 4: Run** the new file, then `uv run pytest -q`. Expected: PASS, whole suite unchanged.
- [ ] **Step 5: Commit** `refactor(service): one place that builds the pipeline's dependencies`.

### Task 2: `check_fit`, and `fit` becomes a caller

**Files:**
- Create: `core/src/lazyapply_core/service/fit.py`
- Modify: `core/src/lazyapply_core/service/__init__.py`, `core/src/lazyapply_core/cli/fit.py` (delete `_pipeline` and its imports, keep `_print`, `_print_gaps`)
- Test: `core/tests/test_service_fit.py`

**Interfaces:**
- Consumes: `Deps`, `USER_ERRORS` (Task 1).
- Produces: `@dataclass(frozen=True) class FitCheck` with `role: Role`, `report: FitReport`, `profile: Profile`, `evidence: dict[str, Evidence]` (keyed by `evidence_id`; this is what `plan_for` and `compose_cv` already take). `check_fit(role_text: str, *, profile: Profile, evidence: dict[str, Evidence], deps: Deps, top_k: int) -> FitCheck`.

- [ ] **Step 1: Write failing tests.** `test_check_fit_matches_the_report_the_fit_command_writes`: run `check_fit` on `data/example/roles/strong-match.txt` text with fake deps, run `lazyapply fit … --json-out`, assert `report.model_dump_json(indent=2)` equals the file. Docstring: catches a service that re-derives the verdict differently from the command it replaced. `test_check_fit_searches_only_the_given_profile`: seed a second profile's points in the shared store, assert no cited evidence id belongs to it. Docstring: catches a `profile_id` dropped in the move (slice 1's isolation, now crossing a new seam).
- [ ] **Step 2: Run** `uv run pytest tests/test_service_fit.py -v`. Expected: FAIL, `check_fit` not defined.
- [ ] **Step 3: Implement** `check_fit`: `extract_role`, `build_pack(profile_id=profile.profile_id)`, `evaluate_fit(... profile_version=profile_version(profile))`, exactly the calls `_pipeline` made. Then in `cli/fit.py` read the file, load profile and evidence from settings, call `build_deps` and `check_fit`, catch `USER_ERRORS`, print.
- [ ] **Step 4: Run** `uv run pytest tests/test_service_fit.py tests/test_cli_fit.py -v`, then the full suite. Expected: PASS, `test_cli_fit.py` untouched.
- [ ] **Step 5: Commit** `refactor(cli): fit calls the service layer`.

### Task 3: `plan_cv`, and `plan` becomes a caller

**Files:**
- Create: `core/src/lazyapply_core/service/plan.py`
- Modify: `service/__init__.py`, `cli/cv.py` (the `plan` command and `_print_cuts` keep printing; delete `_plan_inputs`), `core/tests/test_cli_cv.py` (Deviation 2: replace the `_plan_inputs` import and call with `check_fit`)
- Test: `core/tests/test_service_plan.py`

**Interfaces:**
- Consumes: `FitCheck`, `Deps`.
- Produces: `@dataclass(frozen=True) class CvPlan` with `selection: SelectionPlan`, `plan_key: str`. `plan_cv(fit: FitCheck, *, deps: Deps, now: str, model_id: str) -> CvPlan`. `model_id` is `settings.composition_model`, as `plan` passes it today; the key identifies the composer, not the evaluator (an existing test pins this).

- [ ] **Step 1: Write failing tests.** `test_plan_cv_key_equals_the_key_compose_will_use`: `plan_cv(...).plan_key` equals `compose.keys.plan_key` of `with_projects(plan_for(...))` built by hand (`generate_cv` does not exist yet; Task 4 adds the cross-check). Docstring: catches a plan that skips `with_projects` and prints a key no CV is stored under. `test_plan_cv_on_a_skip_verdict_makes_no_model_call`: use the weak-match role with a counting composer wrapper; assert zero calls and empty `summary_opening`. Docstring: catches a title or ranking call made before the verdict gate. `test_plan_cv_raises_value_error_for_an_unknown_employer`: copy the case from `test_plan_aborts_cleanly_when_an_employer_is_missing_from_the_profile`.
- [ ] **Step 2: Run** `uv run pytest tests/test_service_plan.py -v`. Expected: FAIL, `plan_cv` not defined.
- [ ] **Step 3: Implement** `plan_cv` by moving the body of the `plan` command between "opening = ''" and `plan_key(...)`: `opening_for` and `with_projects` only on GENERATE, `plan_for` always. `plan` in `cli/cv.py` becomes: read file, build deps, `check_fit`, `plan_cv`, print.
- [ ] **Step 4: Run** `uv run pytest tests/test_service_plan.py tests/test_cli_cv.py -v`, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `refactor(cli): plan calls the service layer`.

### Task 4: `generate_cv`, and `cv` becomes a caller

**Files:**
- Create: `core/src/lazyapply_core/service/generate.py`
- Modify: `service/__init__.py`, `cli/cv.py` (delete `_compose`; `cv` keeps `--preview`, the font check, `out.write_bytes` and the summary line)
- Test: `core/tests/test_service_generate.py`

**Interfaces:**
- Consumes: `FitCheck`, `Deps`.
- Produces: `generate_cv(fit: FitCheck, *, deps: Deps, now: str, max_spend: float | None) -> ComposeResult` (the existing `compose.pipeline.ComposeResult`; no second result type). Passes `run=None if fake` as today: add `fake: bool` to `Deps` so the service need not guess.

- [ ] **Step 1: Write failing tests.** `test_generate_cv_over_the_spend_cap_raises_before_any_call` (counting composer, zero calls, `CompositionError`). `test_generate_cv_second_call_is_reused_with_a_zero_estimate` (`reused is True`, `estimate.worst_case_usd == 0.0`). Docstring: catches pricing a run that makes no calls, which would let `--max-spend` refuse a free CV. `test_generate_cv_on_borderline_raises_composition_error`. `test_generate_cv_key_equals_plan_cv_key`: on the example strong-match role, `generate_cv(...).plan_key == plan_cv(...).plan_key`. Docstring: catches the plan command and the cv command drifting onto different keys. `test_importing_the_service_does_not_import_weasyprint`: subprocess, copy the pattern of `test_importing_the_cli_does_not_import_weasyprint`. Docstring: catches a module-level render import that costs every command the WeasyPrint banner and relaunch.
- [ ] **Step 2: Run** `uv run pytest tests/test_service_generate.py -v`. Expected: FAIL, `generate_cv` not defined.
- [ ] **Step 3: Implement** `generate_cv` as a call to `compose_cv` with the arguments `_compose` passed. Rewrite `cv` to: font check, read file, build deps, `check_fit`, `generate_cv`, write PDF, print estimate and the `wrote …` line unchanged.
- [ ] **Step 4: Run** the full suite, ruff, format, mypy. Then the Workflow render command and open `/tmp/check.pdf`; compare to a PDF rendered on `main` with `cmp`. Expected: byte-identical.
- [ ] **Step 5: Docs, then commit.** Add `service/` to the Structure block in `CLAUDE.md` and a line to `.claude/rules/naming-structure.md` Package boundaries (`service/` imports no `cli/`, prints nothing, returns domain types); note in `code-style.md` that `cli/cv.py` shrank, with its measured line count; README likely needs no change. Commit `refactor(cli): cv calls the service layer`.

---

## Self-review

- **Spec coverage:** `check_fit`, `plan_cv`, `generate_cv` (Tasks 2-4); CLI files shrink to option tables plus a call (Tasks 2-4); returns domain types, no path or string (all); suite untouched as proof (Global Constraints, Deviation 2). `revise_cv`, `render_cv` deferred by Deviation 1.
- **Types:** `Deps`, `FitCheck`, `CvPlan` and `USER_ERRORS` are defined in the task that produces them and used with the same names later. `ComposeResult` is reused, not redefined.
