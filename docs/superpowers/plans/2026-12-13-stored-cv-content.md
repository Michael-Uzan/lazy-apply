# Stored CV Content and Versions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A stored CV keeps the `CvContent` it was rendered from, and each `plan_key` can hold several versions with a movable "current" pointer, so slice 4 can revise, re-render and undo.

**Architecture:** `CvStore` changes from one flat directory per `plan_key` to one `vN/` directory per version plus a `current` pointer file. `persist` hands the store the final `CvContent` already sitting in graph state. No behaviour a user can see changes: a fresh compose writes `v1`, a reuse reads `current`.

**Tech Stack:** pydantic v2 (`CvContent.model_dump_json` / `model_validate_json`), pathlib, pytest.

**Spec:** `docs/superpowers/specs/2026-12-13-pre-api-design.md`, section 3.

## Global Constraints

- "`CvStore.put` also writes `content.json` (the `CvContent`). The 'any of the three files missing is a miss' rule becomes four."
- "Each revision writes a new version under the same `plan_key`, so undo is a pointer move and costs nothing."
- "`TEMPLATE_VERSION` is not bumped: the page is unchanged." Same for `PROMPT_VERSION`: no cache key changes.
- Behaviour does not change. The existing suite passes with only the store's own tests and the `put` call sites touched.
- No network in tests; fakes only. No real data in tests or docs (`data/example/` only).

## Deviations from the spec (raise at the gate)

1. **Layout.** The spec says four files. Versions need a place to live, so the four files move under `<plan_key>/v<N>/` and `<plan_key>/current` holds the live number. Still a plain filesystem, still inspectable by hand.
2. **Old directories are misses.** A flat `<plan_key>/cv.pdf` from before this slice is not read and not migrated. Derived data: one recompute per CV, and `.cache/` is local. Cheaper than migration code that runs once.
3. **Store API ahead of its caller.** `versions` and `checkout` have no non-test caller until slice 4. Kept because "versions" is this slice's deliverable, and tested here so slice 4 builds on something proven.

## Review Focus

- Interrupted `put` (version dir half written): `current` must keep pointing at the old, complete version. Test in Task 1.
- `current` pointing at a deleted or partial version: `get` is a miss, not a crash. Task 1.
- `content.json` that no longer fits `CvContent` (field renamed later): miss, same rule as the manifest. Task 1.
- Two `put`s under one `plan_key` (a miss after corruption, then recompute): numbers must not collide or overwrite. Task 1.
- Stored `content.json` and `cv.html` disagree (trim loop edits content after the first render): persisted content must be the one the HTML was built from. Task 2.

## File Structure

- Modify `core/src/lazyapply_core/compose/store.py`: versioned layout, `content` on `StoredCv`, `versions`, `checkout`. Stays well under 200 lines of logic.
- Modify `core/src/lazyapply_core/compose/nodes.py` (`persist`, one argument).
- Modify `core/tests/test_cv_store.py`; add one test to `core/tests/test_compose_graph.py`.
- No change to `pipeline.py`, `ComposeResult`, `service/` or the CLI.

---

### Task 1: Versioned store that keeps content

**Files:**
- Modify: `core/src/lazyapply_core/compose/store.py`
- Test: `core/tests/test_cv_store.py`

**Interfaces:**
- Consumes: `CvContent`, `CvManifest` from `lazyapply_core.domain`. Content built through `FakeComposer` + `build_content` via the existing `content_fixtures`, never hand-typed.
- Produces:
  - `StoredCv(pdf: bytes, html: str, content: CvContent, manifest: CvManifest, version: int)`
  - `CvStore.put(plan_key: str, *, pdf: bytes, html: str, content: CvContent, manifest: CvManifest) -> int`: writes the next version, moves `current` to it, returns its number. Version dir written manifest last, pointer moved after, via temp file and `os.replace`.
  - `CvStore.get(plan_key: str, version: int | None = None) -> StoredCv | None`: `None` means `current`.
  - `CvStore.versions(plan_key: str) -> tuple[int, ...]`: complete versions only, ascending.
  - `CvStore.checkout(plan_key: str, version: int) -> StoredCv | None`: moves `current` to `version` if complete; `None` and no change otherwise. This is undo.

- [ ] **Step 1: Rewrite the existing tests to the new `put` signature and add the new ones, as failing tests.** Names and assertions:
  - `test_what_goes_in_comes_back_out`: `put(...) == 1`; `get` returns equal `content`, `version == 1`.
  - `test_each_version_is_four_named_files`: `v1/` holds exactly `content.json, cv.html, cv.pdf, manifest.json`; `current` reads `1`. Catches one opaque blob and a store that forgets the content.
  - `test_a_second_put_is_a_new_version_and_becomes_current`: `put` twice returns 2; `get` is v2; `get(key, 1)` still v1 byte for byte. Catches overwrite in place.
  - `test_checkout_moves_current_back_and_costs_nothing`: after `checkout(key, 1)`, `get(key)` is v1 and `versions` is still `(1, 2)`. Catches undo that deletes.
  - `test_checkout_of_a_missing_version_changes_nothing`: returns `None`, `current` unchanged.
  - `test_an_interrupted_put_leaves_current_on_the_old_version`: delete `v2/manifest.json` after a second put and set `current` back to `1` (simulating the crash point); `get(key)` is v1, `versions` is `(1,)`. Catches pointer-before-files ordering.
  - `test_a_put_after_a_partial_version_does_not_reuse_its_number`: partial `v2/` on disk, next `put` returns 3. Catches `len(versions)+1` numbering.
  - `test_current_pointing_at_a_missing_version_is_a_miss`: `current` says `7`; `get` is `None`. Catches a store that raises.
  - `test_unreadable_content_is_a_miss_not_a_crash`: write `{not json` and, separately, valid JSON of the wrong shape to `content.json`; both give `None`. Catches `model_validate_json` outside the existing `except`.
  - Keep the existing partial-write tests, retargeted at `v1/`, plus a missing-`content.json` case.
  - `test_an_old_flat_directory_is_a_miss`: `<key>/cv.pdf`, `cv.html`, `manifest.json` with no `current` gives `None`. Catches an accidental fallback to the old layout.

- [ ] **Step 2: Run `uv run pytest tests/test_cv_store.py -q`.** Expected: FAIL on the new signature (`unexpected keyword 'content'`), not on a typo.

- [ ] **Step 3: Implement the four methods and `StoredCv` in `store.py`.** Next version number is `max(every vN directory on disk, complete or not) + 1`. `current` is parsed as an int and any `ValueError`/`OSError` is a miss. Extend the existing `except` to cover `content.json`. Rewrite the module docstring: four files per version, the pointer, why the pointer moves last, and the sentence about old flat directories being misses.

- [ ] **Step 4: Run `uv run pytest tests/test_cv_store.py -q`.** Expected: PASS.

- [ ] **Step 5: Commit** (stage by name; the build will be red until Task 2 fixes the caller, so Tasks 1 and 2 go in one commit unless a gate says otherwise).

### Task 2: `persist` stores the content the HTML was built from

**Files:**
- Modify: `core/src/lazyapply_core/compose/nodes.py` (`persist`, and its docstring)
- Modify: other `store.put(` call sites that fail (grep: `tests/test_cache_savings.py`, `tests/test_cli_cv.py`, `tests/test_eval_cv.py`, `tests/test_compose_graph.py`), only where they call `put` directly
- Test: `core/tests/test_compose_graph.py`

**Interfaces:**
- Consumes: Task 1's `CvStore.put(..., content=...)`; `state["content"]`, which `render` and `fill` already overwrite with the post-trim, post-fill value next to `state["html"]`.

- [ ] **Step 1: Write the failing test** `test_the_stored_content_is_the_content_the_stored_html_was_built_from` in `test_compose_graph.py`. Run the graph with `FakeComposer` and a `CvStore(tmp_path)` over the example profile; read `get(plan_key)`; assert `assemble(profile, stored.content)` equals `stored.html`, trying the profile with and without hobbies (the render loop may have dropped the line). Docstring: catches persisting the pre-trim `content` or the one `select` built, which round-trips fine and re-renders to a different page.

- [ ] **Step 2: Run it.** Expected: FAIL with a `TypeError` on `put` missing `content` (right reason: `persist` has not been updated).

- [ ] **Step 3: Pass `content=state["content"]` in `persist`.** Update the persist docstring to say content is stored beside the HTML for the same reason as the HTML. Fix any direct `put` call in the other tests with a content from `content_fixtures`.

- [ ] **Step 4: Full gate**, from `core/`: `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`. Expected: all pass, no test outside the store's own touched except `put` call sites.

- [ ] **Step 5: Run the real path:** `uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --in-memory --top-k 5 --data-dir ../data/example --out /tmp/check.pdf`, then `find .cache/cvs -path '*<key>*'` shows `current`, `v1/` with four files. Run it a second time: output says reused, PDF byte-identical. Open the PDF.

### Task 3: Docs sweep and gate

- [ ] **Step 1:** grep `README.md`, `CLAUDE.md`, `.claude/rules/`, `docs/` for "three files", `manifest.json`, `cv.html` and the `compose/` line in CLAUDE.md ("whole CVs per plan_key ... inspectable by hand"). Update only what is now wrong; most likely one sentence, possibly nothing.
- [ ] **Step 2:** Show the owner the diff, the `.cache/cvs` tree and the PDF. Wait for the word. Then commit, push, PR `feat: stored CVs keep their content and versions`, with `README:`, `.claude:` and `Verified:` lines. Never merge.

## Self-review

- Spec coverage: content stored (T1, T2), four-file miss rule (T1), versions and pointer undo (T1), `TEMPLATE_VERSION` untouched (constraints). The `--max-spend`, revision and CLI parts of the spec are slices 4 and 5.
- Types: `put` returns `int`; `StoredCv.version` is `int`; `get`/`checkout` agree on `StoredCv | None`.

## Open questions for the owner

1. **Hobbies line.** Slice 4 re-renders from `content.json` alone. The trim loop drops the hobbies line to fit, and that is not recorded. Recommendation: do not store it; a re-render starts from the full profile and the same loop re-decides, which is deterministic. The alternative is a `hobbies_dropped` flag in the manifest. Fine?
2. **Old cache directories** become misses (deviation 2) rather than migrated. OK?
