# Profile Scope Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every stored evidence point belongs to one profile, and every search, upsert and delete is scoped to one, so profiles cannot see or disturb each other.

**Architecture:** `profile.json` gains a required `profile_id` slug. The vector store takes `profile_id` as a required keyword on `upsert`, `search` and a new `delete_profile`, so a caller cannot forget it. The payload carries `profile_id` beside the evidence, the point id derives from `(profile_id, evidence_id)`, and ingest replaces a profile's points instead of only adding. One collection, a payload filter.

**Tech Stack:** Python 3.12, pydantic v2, qdrant-client, pytest, mypy strict.

**Spec:** `docs/superpowers/specs/2026-12-13-pre-api-design.md`, section 1. This is slice 1 of 6.

## Global Constraints

- Branch `feat/profile-scope` cut from `origin/main`. Never commit to `main`. Stage files by name.
- `domain/` imports nothing from a sibling package. `Evidence` is **not** changed (see Deviations).
- Offline suite: no network, no key. The Qdrant contract params skip themselves without a server.
- `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` passes from `core/` before asking to commit.
- Never read, print or paste `data/michael` or `data/michael-mechanical`. Only `data/example/` and `data/demo/` are touched.
- Every test docstring names the wrong implementation it would catch.
- No dependency added. No tunable number added.

## Deviations from the spec (raise at the gate)

1. **`Evidence` does not gain `profile_id`.** The store takes it as a parameter and writes it into the payload instead. Ten test files build `Evidence` by hand, and the field would add nothing the store's required keyword does not already enforce. The domain type stays pure.
2. **No cache keys change.** `plan_key` already folds in `profile_version` (a hash of the facts), and bullet, judgment, title and rank keys hash the evidence content. Two profiles cannot share an entry unless their content is identical, in which case sharing is correct. Task 3 pins this with a test rather than adding a field.
3. **Point ids are derived from `(profile_id, evidence_id)`.** The spec missed this: ids like `ev_northwind__graphql` are only unique within a profile, so two profiles would overwrite each other's points.

## Review Focus

- Two profiles with the same `evidence_id`: neither overwrites the other (Task 2).
- Embedding fails mid-ingest: the profile's existing points survive (Task 3).
- Searching an unknown profile returns nothing and does not raise (Task 2).
- `profile_id` with spaces, capitals or empty: rejected at load, naming the field (Task 1).
- Re-running the alias repoint: idempotent, and a second run changes nothing (Task 2).
- A profile ingested with zero evidence blocks clears its old points rather than leaving them (Task 3).

---

### Task 1: `profile_id` on the profile

**Files:**
- Modify: `core/src/lazyapply_core/domain/profile.py` (add the field and its type)
- Modify: `core/src/lazyapply_core/ingest/profile.py` (add `profile_id_for`)
- Modify: `data/example/profile.json`, `data/demo/profile.json` (add `"profile_id"`)
- Test: `core/tests/test_profile.py`

**Interfaces:**
- Produces: `ProfileId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]` in `domain/profile.py`; `Profile.profile_id: ProfileId`; `profile_id_for(settings: Settings) -> str` in `ingest/profile.py`, loading `settings.profile_path`.

- [ ] **Step 1: Write failing tests** in `test_profile.py`: `test_profile_requires_a_profile_id` (missing field → `ParseError` whose message contains `profile_id`); `test_profile_id_must_be_a_lowercase_slug` parametrised over `"Dana Levi"`, `""`, `"dana_levi"`, `"-dana"`, each raising `ParseError` naming `profile_id`; `test_profile_id_for_reads_the_settings_profile` loads `data/example` and asserts `"dana-levi"`. Docstring for the slug test: catches a plain `str` field, which would let a space reach a Qdrant filter and a cache path.
- [ ] **Step 2: Run** `uv run pytest tests/test_profile.py -v`. Expected: FAIL (field unknown / `profile_id_for` missing), not an import typo.
- [ ] **Step 3: Implement** the field, the type and `profile_id_for` (loads with `load_profile`, returns the field). Add `"profile_id": "dana-levi"` to the example profile and an appropriate slug to the demo profile.
- [ ] **Step 4: Run** the same command. Expected: PASS. Then `uv run pytest -q` to see which other tests build a `Profile` without the field; add it to those helpers.
- [ ] **Step 5: Commit** `feat(domain): give every profile an id`.

### Task 2: A profile-scoped vector store

**Files:**
- Modify: `core/src/lazyapply_core/store/base.py`, `store/memory.py`, `store/qdrant.py`
- Modify: `core/src/lazyapply_core/config.py` (`collection_version` → `"evidence_v2"`, docstring says why: the payload gained `profile_id`)
- Test: `core/tests/test_vector_store_contract.py` (runs against both stores)

**Interfaces:**
- Produces, on `VectorStore`:
  - `upsert(self, evidence: Sequence[Evidence], vectors: Sequence[Vector], *, profile_id: str) -> None`
  - `search(self, vector: Vector, *, limit: int, profile_id: str) -> tuple[ScoredEvidence, ...]`
  - `delete_profile(self, *, profile_id: str) -> None`
  - `count(self, *, profile_id: str | None = None) -> int` (None counts all)
  - `point_id(profile_id: str, evidence_id: str) -> str` in `store/qdrant.py`, uuid5 over both.

- [ ] **Step 1: Write failing contract tests**, each run for memory and Qdrant:
  - `test_search_only_returns_the_asked_profile`. Catches a filter applied to the wrong field, or not at all.
  - `test_same_evidence_id_in_two_profiles_does_not_collide`: upsert `ev_test__a` for `"one"` and `"two"`, assert `count() == 2` and each profile finds its own text. Catches a point id derived from `evidence_id` alone.
  - `test_delete_profile_removes_only_that_profile`.
  - `test_search_for_an_unknown_profile_is_empty`.
  - `test_count_can_be_scoped`.
  - Qdrant only: `test_ensure_collection_repoints_the_alias`. Create a store whose alias points at an old collection, call `ensure_collection`, assert the alias now resolves to the new one and a second call changes nothing.
- [ ] **Step 2: Run** `uv run pytest tests/test_vector_store_contract.py -v`. Expected: FAIL on missing keyword arguments.
- [ ] **Step 3: Implement** the in-memory store (key `(profile_id, evidence_id)`), then the Qdrant store: write `profile_id` into the payload, index it as `KEYWORD`, filter `search` and `count` with `models.Filter(must=[FieldCondition(key="profile_id", match=MatchValue(...))])`, delete by the same filter. `_to_evidence` must still validate, since `Evidence` ignores the extra key. In `ensure_collection`, when the alias exists but points at another collection, swap it in one `update_collection_aliases` call (delete then create). Update the module docstring: the alias repoint is now real, not future.
- [ ] **Step 4: Run** the contract file. Expected: PASS for memory; Qdrant params PASS with `docker compose up -d`, otherwise skipped.
- [ ] **Step 5: Do not commit yet.** Callers fail to type-check until Task 3, so Tasks 2 and 3 land as one commit.

### Task 3: Callers pass the profile; ingest replaces

**Files:**
- Modify: `core/src/lazyapply_core/ingest/pipeline.py`, `retrieve/retriever.py`
- Modify: CLI call sites, found by `uv run mypy`: `cli/ingest.py`, `cli/fit.py`, `cli/pack.py`, `cli/cv.py`, `cli/eval.py`, `cli/_eval_cv.py`, and `evals/runner.py` if it searches
- Test: `core/tests/test_pipeline.py`, `core/tests/test_retriever.py`, `core/tests/test_cli_ingest.py`

**Interfaces:**
- Consumes: `profile_id_for`, the scoped `VectorStore` from Tasks 1-2.
- Produces: `ingest(settings, *, embedder, store) -> IngestResult` reads its own `profile_id_for(settings)`; `build_pack(role, *, embedder, store, top_k, profile_id: str)`.

- [ ] **Step 1: Write failing tests:**
  - `test_ingest_removes_evidence_that_left_the_files`: ingest two blocks, delete one from the directory, re-ingest, `store.count(profile_id=…) == 1`. Catches an upsert-only ingest, the cause of the stale-employer failure.
  - `test_failed_embedding_keeps_the_existing_points`: embedder raising `EmbeddingError`, assert counts unchanged afterwards. Catches delete-before-embed.
  - `test_ingest_with_no_blocks_clears_the_profile`.
  - `test_two_profiles_ingested_into_one_store_stay_apart`: ingest `data/example` and `data/demo` into one `InMemoryStore`, search with each id, assert every hit's `source_file` and company belong to that profile.
  - `test_build_pack_searches_only_its_profile` in `test_retriever.py`.
  - `test_two_profiles_share_no_cache_entries` (deviation 2): build `plan_key` for the same role under two profiles with different facts and assert the keys differ. Catches a cache that ignores the profile.
- [ ] **Step 2: Run** each. Expected: FAIL on the scoping behaviour, not on a typo.
- [ ] **Step 3: Implement** in `ingest()`: load, embed, **then** `delete_profile`, **then** `upsert`. Thread `profile_id` through `build_pack` and every call `mypy` flags. The `search` CLI command reads `profile_id_for(settings)`.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all green, count unchanged or higher.
- [ ] **Step 5: Commit** `feat: ingest replaces a profile's points and retrieval is scoped to it`.

### Task 4: Gate, docs and the migration note

**Files:**
- Modify: `CLAUDE.md` (the `store/` line: scoped by profile), `README.md` only if a command or claim became wrong
- Modify: `.claude/rules/data-privacy.md` only if it still says the collection is shared

- [ ] **Step 1:** From `core/`: `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`. Expected: all pass.
- [ ] **Step 2:** With Qdrant up, ingest `data/example` and `data/demo` without `--in-memory`, then `uv run lazyapply search "react" --data-dir ../data/example` and the same for demo. Expected: each lists only its own evidence ids. Show the owner the two outputs.
- [ ] **Step 3:** Run `cv ../data/example/roles/strong-match.txt --fake --in-memory --top-k 5 --data-dir ../data/example --out /tmp/check.pdf` and confirm it is unchanged.
- [ ] **Step 4:** Tell the owner, at the gate, what only they can do: add `"profile_id"` to `data/michael/profile.json` and `data/michael-mechanical/profile.json`, and delete the old `evidence_v1` collection from the Qdrant dashboard. Nothing here reads or edits those files.
- [ ] **Step 5:** Stop. Show the diff and the two search outputs, and wait for approval before committing the docs and opening the PR.
