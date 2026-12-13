# Project fill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Spend spare page room on projects, ranked for the role by a cached model call, with a code-written link line for the rest.

**Architecture:** A ranker (model call, cached, ids constrained to the offered set) orders the profile's unplanned projects before the plan is built. Code owns everything after: the floor of two full entries joins the plan (so it is in `plan_key`); a post-render `fill` node adds more entries while the page still fits; a link line lists what is left. No model text ever carries a name, URL or date.

**Tech Stack:** Python 3.12, pydantic v2 (frozen), LangGraph, WeasyPrint, pytest, ruff, mypy strict.

**Spec:** `docs/superpowers/specs/2026-12-13-project-fill-design.md`

## Global Constraints

- Branch `fix/project-underfill`; never commit to `main`; stage files explicitly, never `git add -A`.
- **Stop at the end of each task** (workflow review gate): explain, show it running, wait for the word. Do not start the next task unprompted.
- Every number lives in `config.py` or a documented module constant: floor `MIN_PROJECTS = 2`, added-project ceiling `MAX_ADDED_PROJECTS`, link-line ceiling `MAX_LINK_PROJECTS`. Measure the last two by rendering; do not guess.
- Prompt text only in a `prompts.py`; layout of the prompt in its own module; no number inside a prompt string (format it in from a constant).
- External service = `Protocol` in `base.py` + one real + one fake. Tests offline, no network.
- Telemetry records tokens, model, latency, cost only; never prompt or response text.
- Examples, tests and docs use `data/example/` only; `data/michael*` never leaves the machine (model calls excepted).
- Every test docstring names the wrong implementation it would catch.
- Bump `TEMPLATE_VERSION` (3 -> 4) in `compose/keys.py`: what the render loop adds changed.
- Before each commit, from `core/`: `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
- Existing files near the ceiling (`quota.py`, `parser.py`, `evals/runner.py`): add nothing to them.

## Review Focus

- Profile with no projects at all: no Projects heading, no crash, no ranker call.
- Ranker returns an id it was not offered, a duplicate, or omits some: unoffered/duplicate ids are a `CompositionError`; omitted ids are appended in a fixed code order, so the result is total and deterministic.
- A project already in the plan (matched) never appears again, in the fill or on the link line.
- A project with no links (e.g. a mechanical-design entry) prints its name only: no empty brackets or stray separators.
- Same ranking -> same `plan_key`; different ranking order -> different key (a stale CV must not be reused for a different fill).
- The fill never costs experience content: a project that forces a trim is rejected and the page is the one before it.

---

### Task 1: The project ranker

**Files:**
- Create: `core/src/lazyapply_core/compose/projects/__init__.py`, `base.py`, `schema.py`, `prompts.py`, `brief.py`, `claude.py`, `fake.py`, `rank.py`
- Modify: `core/src/lazyapply_core/config.py` (knobs), `core/src/lazyapply_core/cli/` composer factory (`build_project_ranker(settings, *, fake, run)`, beside `build_composer`)
- Test: `core/tests/test_project_rank.py`, `core/tests/test_project_brief.py`, `core/tests/test_claude_project_ranker.py`

**Interfaces:**
- Produces: `class ProjectRanker(Protocol)` with `model_id: str` property and `rank(self, role: Role, candidates: tuple[ProjectDigest, ...]) -> RankedProjects`.
- Produces: `ProjectDigest(position_id: str, name: str, blocks: tuple[str, ...])` (frozen; `blocks` = each block's title plus its tags line, not the prose); `RankedProjects(order: tuple[ProjectPick, ...])`; `ProjectPick(position_id: str, reason: str)`.
- Produces: `rank_projects(role, candidates, *, ranker, cache) -> tuple[str, ...]` in `rank.py`: position ids, best first, always a permutation of the candidates.
- Produces: `ProjectRankCache(directory: Path)` with `get(key) -> RankedProjects | None` / `put(key, value)`, same bad-file-is-a-miss rule as `compose/cache.py`; `ranking_key(role_id, candidates, *, model_id, prompt_version) -> str` via `content_hash`.

- [ ] **Step 1: Failing tests (offline, `FakeProjectRanker`)**
  - `test_omitted_ids_are_appended_in_candidate_order`: ranker returns 1 of 3 -> result is that one then the other two in input order.
  - `test_an_id_that_was_not_offered_is_a_composition_error`: catches a ranker whose output is trusted, letting a model invent a project onto the CV.
  - `test_a_duplicate_id_is_a_composition_error`.
  - `test_the_second_identical_call_is_served_from_cache`: fake counts calls; asserts 1.
  - `test_brief_carries_block_titles_and_tags_but_no_prose` (project_brief): catches sending whole evidence bodies for every project (cost and privacy surface).
  - `test_claude_ranker_sends_expected_request_shape` using the injected `client=`, as `test_claude_composer.py` does.
- [ ] **Step 2: Run them; confirm they fail for the right reason** (`ModuleNotFoundError` for the new package only).
- [ ] **Step 3: Implement.** Schema constrains `position_id` per call (build the allowed-id `Literal`/validator from the candidates, as the composer's schema does for requirement ids; read `compose/schema.py` and copy that seam). Prompt (`prompts.py`) asks for ordering by fit to this role: end-to-end over vanilla frontend, AI/RAG/embeddings over a small app for an AI role, tested/routed/stateful over one-screen demos, recent over old, always relative to the role; reason is one short line. `PROJECT_RANK_PROMPT_VERSION = 1` constant lives in `compose/keys.py` beside `PROMPT_VERSION`. Fake: alphabetical by `position_id`, so tests are deterministic.
- [ ] **Step 4: Run the new tests, then the full suite, lint, format, mypy.**
- [ ] **Step 5: Commit** `feat(compose): rank unplanned projects for a role`. **Stop: gate 1.**

### Task 2: Floor of two projects, in the plan and the key

**Files:**
- Create: `core/src/lazyapply_core/compose/floor.py`
- Modify: `core/src/lazyapply_core/domain/plan.py` (`SelectionPlan.project_order: tuple[str, ...] = ()`), `compose/plan.py` (a `project_positions` helper reused from `_position_plan`), `compose/pipeline.py` (`plan_for(..., project_order=())`; `compose_cv` takes `project_ranker`, `project_ranks: ProjectRankCache | None`), `compose/keys.py` (`plan_key` joins `project_order`; `TEMPLATE_VERSION = 4`), `cli/cv.py` (`plan` prints the floor's additions and the order)
- Test: `core/tests/test_compose_floor.py`, extend `test_compose_keys.py`, `test_pipeline.py`

**Interfaces:**
- Consumes: Task 1 `rank_projects`, `ProjectDigest`.
- Produces: `unplanned_projects(plan: SelectionPlan, evidence: tuple[Evidence, ...]) -> tuple[ProjectDigest, ...]` (projects with at least one evidence block whose `position_id` is not in the plan; order = evidence-file order).
- Produces: `apply_floor(plan: SelectionPlan, *, order: tuple[str, ...], profile: Profile, evidence: tuple[Evidence, ...], minimum: int = MIN_PROJECTS) -> SelectionPlan` — sets `project_order=order`, and promotes the top-ranked unplanned projects until the plan holds `minimum` PROJECT positions or none remain. A promoted project carries `PROJECT_BULLETS` entries (the quota's number), one per block in evidence order, `requirement_id = FILL_ID = "project_fill"`, `rank = FILL_RANK = 5` (below history's 4, so the trim loop drops them first). Pure; no model, no clock.

- [ ] **Step 1: Failing tests**
  - `test_the_floor_promotes_the_best_ranked_until_two_projects`: one planned project + order [b, a, c] -> plan has planned + b.
  - `test_a_planned_project_is_not_promoted_again` (Review Focus 3).
  - `test_no_unplanned_projects_leaves_the_plan_unchanged` (Review Focus 1).
  - `test_promoted_entries_rank_below_history`: catches a floor project outranking real work in the trim loop.
  - `test_plan_key_changes_with_project_order_and_not_without`: Review Focus 5; also asserts the key moved because of `TEMPLATE_VERSION`.
- [ ] **Step 2: Run; confirm they fail for the right reason.**
- [ ] **Step 3: Implement.** Reuse `_position_plan` for facts (label, links, period); the PROJECT branch is tested first there, keep it so. `build_plan` stays untouched: the floor is a separate pure step applied in `plan_for` *after* `apply_quota`, so the quota's tests still say what they said. In `compose_cv` and `plan`, call `rank_projects` once, before `plan_for`, exactly where `opening_for` is called, and only when the verdict is GENERATE.
- [ ] **Step 4: Run new tests, then the full gate.** `uv run lazyapply plan ../data/example/roles/strong-match.txt --fake --in-memory --data-dir ../data/example` shows the floor.
- [ ] **Step 5: Commit** `feat(compose): guarantee two projects on the CV`. **Stop: gate 2.**

### Task 3: The link line

**Files:**
- Create: `core/src/lazyapply_core/compose/link_line.py`
- Modify: `domain/cv.py` (`CvContent.more_projects: tuple[CvEntry, ...] = ()`), `compose/content.py` (`build_content(..., more_projects=())`), `templates/cv.html.j2` (a one-line `data-budget="project_links"` element after the project entries, only when non-empty), `compose/layout.py` (`BUDGET["project_links"] = 1`), `compose/render/loop.py` (`_expected_urls` includes `more_projects` links), `config.py` (`MAX_LINK_PROJECTS`, measured)
- Test: `core/tests/test_link_line.py`, extend `test_assemble.py`, `test_render_loop.py`

**Interfaces:**
- Consumes: Task 2 `SelectionPlan.project_order`, `unplanned_projects`.
- Produces: `link_entries(plan: SelectionPlan, *, profile: Profile, evidence: tuple[Evidence, ...], limit: int = MAX_LINK_PROJECTS) -> tuple[CvEntry, ...]` — the unplanned projects in rank order, label/links from evidence front matter, no bullets, cut to `limit`.
- Produces: `fit_link_line(profile: Profile, content: CvContent) -> FitResult` in `link_line.py` — render; while `verify_layout` reports `LINE_BUDGET` on the link line, drop the last entry and re-render; if empty, return content with `more_projects=()`.

- [ ] **Step 1: Failing tests**
  - `test_link_line_names_and_urls_come_only_from_evidence` (build from a real fixture through `build_content`, per testing rules): catches a line assembled from model text.
  - `test_a_project_without_links_prints_its_name_only` (Review Focus 4).
  - `test_link_line_that_overflows_loses_its_tail_not_its_head`: lowest-ranked goes first.
  - `test_link_line_urls_are_expected_by_the_link_check`: catches `LINK_MISMATCH` on every CV that has the line (the failure `render/loop.py` already documents for project links).
  - `test_the_line_is_absent_when_there_are_no_candidates` (Review Focus 1).
- [ ] **Step 2: Run; confirm they fail for the right reason.**
- [ ] **Step 3: Implement.** Separator ` | `; a link renders as `Name` (hyperlinked label) followed by `(Code)` / `(App)` anchors from `CvEntry.links`. Measure `MAX_LINK_PROJECTS` with real renders against the example profile and record the measurement in its docstring, as `quota.py` does.
- [ ] **Step 4: Full gate; render the example CV and open it:** `uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --in-memory --top-k 5 --data-dir ../data/example --out /tmp/check.pdf`.
- [ ] **Step 5: Commit** `feat(compose): list the remaining projects on one line`. **Stop: gate 3.**

### Task 4: The room fill

**Files:**
- Create: `core/src/lazyapply_core/compose/fill.py`
- Modify: `compose/nodes.py` (thin `fill_node(composer)` after `render`), `compose/graph.py` (`render -> fill -> coverage`), `config.py` (`MAX_ADDED_PROJECTS`)
- Test: `core/tests/test_compose_fill.py`, extend `test_compose_graph.py`

**Interfaces:**
- Consumes: Tasks 2-3, `render_to_fit`, `Composer.write_position`, `build_content`.
- Produces: `fill_projects(*, profile, plan, bullets, summary, evidence, role, composer, cache, rendered_ok: FitResult, limit: int = MAX_ADDED_PROJECTS) -> FillResult` where `FillResult(plan: SelectionPlan, bullets: dict[str, PositionBullets], fit: FitResult, added: tuple[str, ...])`. In rank order: promote the next unplanned project (Task 2's promotion helper), compose it (cache first, as `compose_node` does), `render_to_fit`; **accept only if `violations` is empty and `trims` equals the previous pass's**; the first rejection stops the fill and returns the last accepted state. Then runs `fit_link_line`.

- [ ] **Step 1: Failing tests (fake composer, real renderer)**
  - `test_a_project_that_fits_is_added_in_rank_order`.
  - `test_a_project_that_forces_a_trim_is_rejected_and_stops_the_fill` (Review Focus 6): catches accepting a project that silently removed experience bullets.
  - `test_fill_stops_at_the_ceiling`.
  - `test_added_project_leaves_the_link_line`: no name on both.
  - `test_fill_node_is_a_noop_without_candidates`.
- [ ] **Step 2: Run; confirm they fail for the right reason.**
- [ ] **Step 3: Implement.** The node only unpacks state and calls `fill_projects` (nodes stay thin). The summary is not rewritten after the fill: it was written from the bullets that existed, and a project added later is not promised by it, which is the honest direction. Measure `MAX_ADDED_PROJECTS` and record it.
- [ ] **Step 4: Full gate; render both example roles and open the PDFs.**
- [ ] **Step 5: Commit** `feat(compose): fill spare room with ranked projects`. **Stop: gate 4.**

### Task 5: Wire, eval, show the owner

**Files:**
- Modify: `cli/cv.py` (pass the ranker and cache through; `plan` shows the order, floor, and the line), `evals/` CV assertions (a case: strong-match role on the example profile has >= 1 project and one page), `README.md` / `CLAUDE.md` / `.claude/rules/` only where made wrong (check every time; most need nothing)
- Test: `core/tests/test_cli_cv.py`, `core/tests/test_eval_cv.py`

- [ ] **Step 1: Failing tests:** `cv --fake` on an example role writes a one-page PDF with a Projects section and a link line; `plan --fake` prints the project order.
- [ ] **Step 2: Implement the wiring.** `--cache-dir` covers the ranking cache; `ProjectRankCache` path in `Settings` beside `bullets_cache`.
- [ ] **Step 3: Full gate, then the real-data check the owner asked for:** run `cv` on `data/michael-mechanical/roles/genai-mech-product-engineer.txt` with `--in-memory` and a throwaway `--cache-dir` (wipe it between attempts; a fresh run can fail on judge nondeterminism). Open the PDF and **show the owner before anything is pushed**.
- [ ] **Step 4: Check the diff against README, CLAUDE.md, `.claude/rules/`;** update the memory note `summary-title-repeat-and-project-underfill` to say bug 2 is fixed on this branch.
- [ ] **Step 5: Wait for approval of the PDF. Then commit, push, open the PR** (`fix(compose): fill spare room with ranked projects`, body per workflow: bullets, `README:`, `.claude:`, `Verified:`). Never merge. **Stop: gate 5.**
