# Revisions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A user steers a finished CV through a closed menu of typed moves (`Revision`), each verified and re-rendered as a new stored version, with undo, from `lazyapply moves` / `revise`.

**Architecture:** A `Revision` is a frozen model whose (target, move) pairs are validated against a table. `compose/revise/` holds the pure parts (allowed moves, emphasis terms, suggestions, applying a result to `CvContent`); one new `Composer` method per text kind does the only model call; `service.revise_cv` wires: load stored version -> apply move -> verify -> render/trim -> `CvStore.put`. The model never sees user words: it sees a fixed per-move system prompt, the current text, the cited blocks, and (for EMPHASIZE) a term chosen from a code-built list.

**Tech Stack:** pydantic v2, typer, pytest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-13-pre-api-design.md`, section 4.

## Global Constraints

- "A pair outside this table cannot be constructed (a validator on `Revision`)." Table, **as trimmed for v1** (see Decisions 5 and 6): summary: SHORTER, EMPHASIZE, REGENERATE. bullet: SHORTER, EMPHASIZE, DIFFERENT_EXAMPLE, REGENERATE, DROP. project: DROP. The spec also lists `job` and `SWAP_PROJECT`; both are deferred, and the enum has no member for them (unused code is deleted, not kept for later).
- "The model never sees user words." One system prompt per move in `compose/revise_prompts.py` (prompt text only in a `prompts.py`-style module; numbers formatted in from constants, none typed inside the string).
- "The output uses the existing composer schema and goes through the existing verifiers (citation, numbers, terms, coverage)."
- "`EMPHASIZE(term)` takes a term from `emphasis_terms(position)`... A term with no evidence behind it is not in the list... impossible by construction, not verified afterwards."
- "Suggestions are computed by code, never by a model... The same function builds the greyed list, so the two cannot disagree."
- "Cache key `(position_key, move, term)` in `compose/keys.py`. A new `REVISE_PROMPT_VERSION` beside `PROMPT_VERSION`. Repeating a move is free."
- "A move that overflows the page goes through the existing trim loop. If the trim cannot make room, the revision is refused with a plain message and the stored version is unchanged."
- "`MAX_REVISIONS_PER_CV` in `config.py` (starting value 20, a docstring saying why). Undo does not count."
- No free text to any model; no direct editing. `TEMPLATE_VERSION` and `PROMPT_VERSION` are not bumped. No network in tests; fakes only; `data/example/` only in docs and tests.
- Workflow: branch from `main` (`feat/revisions`), stop at each gate, stage file by file, never merge.

## Findings from reading the code (these shape the plan)

1. **`CvContent` cannot be revised on its own.** `CvBullet` has no `requirement_id` or `evidence_ids`; `nodes._bullets_of` rejoins them by matching bullet text. The manifest keeps `(requirement_id, evidence_id, position_key)` per line but not which printed bullet each belongs to. A bullet-level move needs "the cited blocks", so provenance must be stored. Task 1 adds it to `CvBullet`. This is a deviation from `domain/cv.py`'s "no evidence ids" stance and from the spec's "four files". See open question 1.
2. **A revision needs more than a `plan_key`.** It needs the `Role` (requirements, for coverage and emphasis; now carried in the manifest), the `Profile` and the evidence pack. The manifest now carries the role, so a revision works after `.cache/roles` is cleared; profile and evidence come from the caller (same as `check_fit` takes them). `revise_cv` therefore takes loaded objects, like the rest of `service/`.
3. **The summary is written from the bullets.** Dropping or rewriting a bullet can leave it promising something no longer shown. See open question 3.
4. **Coverage can block a DROP.** Dropping the only line behind a must-have fails `_coverage`; the move is refused with a typed error, not applied.

## Review Focus

- DROP of the last line behind a must-have: refused, stored version unchanged. Task 4.
- EMPHASIZE with a term outside `emphasis_terms`: cannot be constructed through the service (typed error before any model call). Task 3 + 5.
- A move that adds a line and overflows the page, with nothing the trim loop may remove: refused, `current` pointer unchanged. Task 5.
- Repeating the same move on the same bullet: zero model calls the second time. Task 5.
- Revising a CV stored before provenance existed (empty `evidence_ids`): plain "regenerate this CV" error, not a crash. Task 1 + 5.
- A model answer citing a block the bullet was not offered / a new technology / a new number: caught by the existing verifiers, move refused. Task 4.
- `revise` after `--undo`: new version number is one past the highest, not a reuse. Task 6.
- The 21st revision of one CV: refused with the cap message; undo still works. Task 5.

## File Structure

- Modify `domain/cv.py`: `CvBullet.requirement_id`, `CvBullet.evidence_ids` (required, no default). Modify `domain/manifest.py`: `CvManifest.role: Role` (required).
- Modify `compose/content.py`: bridge fills them. Modify `compose/nodes.py`: `_bullets_of` reads them instead of matching text (deletes the workaround).
- Create `domain/revision.py`: `Target`, `Move`, `Revision`, the allowed-moves table, validator. Types only.
- Create `compose/revise/` package:
  - `terms.py`: `emphasis_terms(...)`, `suggestions(...)` (one function builds both lists).
  - `apply.py`: pure `CvContent` surgery: replace one bullet's text, drop a bullet, drop a project, replace a summary.
  - `run.py`: `revise(...)` orchestrates one move: pick the inputs, call the composer, verify, render, return a result or raise `RevisionRefused`.
- Create `compose/revise_prompts.py` (six system prompts, nothing else) and `compose/revise_brief.py` (layout of the user message, unit-testable).
- Modify `compose/schema.py`: no new fields (reuses `ComposedBullet`, `ComposedSummary`). Modify `compose/base.py`: `Composer.revise_bullet`, `Composer.revise_summary`. Modify `compose/claude.py` and `compose/fake.py`.
- Modify `compose/keys.py`: `REVISE_PROMPT_VERSION`, `revision_key(...)`. Modify `compose/cache.py`: `RevisionCache`.
- Modify `config.py`: `MAX_REVISIONS_PER_CV`, `revisions_cache` path.
- Create `service/revise.py`: `revise_cv`, `undo_cv`, `available_moves`. Modify `service/__init__.py`, `service/deps.py` (one cache).
- Create `cli/revise.py` (`moves`, `revise`, one file, thin); modify `cli/cv.py` (print `plan_key`), `cli/__init__.py` (register).
- Tests beside each. Keep every file under ~200 lines of logic; `compose/revise/run.py` is the one at risk, so move/target dispatch is a dict of small functions rather than an if-chain.

---

### Task 1: Provenance and the role on the stored CV

**Files:** `domain/cv.py`, `compose/content.py`, `compose/nodes.py`, tests `test_domain_cv.py`, `test_compose_content.py`, `test_compose_nodes.py`, `test_cv_store.py`.

**Interfaces:**
- Produces: `CvBullet.requirement_id: str`, `CvBullet.evidence_ids: tuple[str, ...]`, `CvManifest.role: Role`. No defaults, so a CV stored before this slice fails validation and is a store miss (recomputed once, same rule as slice 3's flat directories). Written by `build_content` and `nodes._manifest`.

- [ ] Failing tests: `test_a_built_bullet_keeps_the_ids_it_was_written_from` (through `FakeComposer` + `build_content`), `test_the_trim_loop_does_not_lose_provenance`, `test_content_stored_before_provenance_is_a_miss` (catches a default that lets a CV load with empty ids, then fails later at revise time), `test_the_manifest_round_trips_the_role`, `test_coverage_after_trim_reads_ids_not_text` (two bullets with identical text, one dropped: the text-matching `_bullets_of` keeps both).
- [ ] Implement; delete the text-match join in `_bullets_of`.
- [ ] Full suite green. Commit.

### Task 2: `Revision` and the allowed-moves table

**Files:** create `domain/revision.py`, export from `domain/__init__.py`; test `test_domain_revision.py`.

**Interfaces:**
- Produces: `Move` (StrEnum: shorter, emphasize, different_example, regenerate, drop), `Target` (frozen: `kind: summary|bullet|project`, `position_id: str | None`, `index: int | None`), `Revision(target, move, term: str | None)`, `ALLOWED: Mapping[TargetKind, frozenset[Move]]`, `Revision.parse(target: str, move: str, term: str | None)` for the CLI string form.

- [ ] Failing tests: every pair in the table constructs; every pair outside it raises (parametrized over the full 3x5 grid, so a table entry added by mistake is caught); `term` required for emphasize and forbidden otherwise; bullet target needs index, summary forbids position.
- [ ] Implement with a model validator. Commit.

### Task 3: Emphasis terms and suggestions (pure)

**Files:** create `compose/revise/terms.py`; test `test_revise_terms.py`.

**Interfaces:**
- Consumes: `PositionPlan`, `Evidence`, `Role`, `CvContent`, `compose.vocab.tokenize`.
- Produces: `emphasis_terms(position_id, *, content, evidence, role) -> TermList`, `TermList(allowed: tuple[str,...], greyed: tuple[GreyedTerm,...])` where `GreyedTerm(term, reason)`; `suggestions(content, *, evidence, role) -> tuple[Suggestion, ...]` where `Suggestion(target: Target, move: Move, term: str | None, reason: str)`. Both read the same `TermList`, so they cannot disagree.

Allowed = tags and vocabulary of that position's cited blocks, plus role requirements those blocks cover. Greyed = role requirement terms with no evidence in that position, reason `"no evidence for this under <label>"`.

- [ ] Failing tests: a term only in another position's evidence is greyed with a reason, not allowed; a suggestion's EMPHASIZE term is always in `allowed` (property test over the example profile); longest bullet suggests SHORTER; a covered requirement the CV does not mention suggests EMPHASIZE.
- [ ] Implement. Commit.

### Task 4: Pure application and verification of one move

**Files:** create `compose/revise/apply.py`, `compose/revise_prompts.py`, `compose/revise_brief.py`; modify `compose/base.py`, `compose/fake.py`, `compose/claude.py`, `compose/keys.py`, `compose/cache.py`; tests `test_revise_apply.py`, `test_revise_brief.py`, `test_compose_fake.py`, `test_claude_composer.py`, `test_compose_keys.py`.

**Interfaces:**
- `Composer.revise_bullet(move: Move, *, text: str, cited: tuple[Evidence, ...], term: str | None, role: Role, profile: Profile) -> ComposedBullet`
- `Composer.revise_summary(move: Move, *, text: str, bullets: tuple[ComposedBullet, ...], term: str | None, role: Role, profile: Profile) -> ComposedSummary`
- `revision_key(position_key: str, move: Move, term: str | None) -> str`; `RevisionCache.get/put` returning `ComposedBullet`/`ComposedSummary` JSON.
- `apply.replace_bullet(content, target, text) -> CvContent`, `apply.drop_bullet(...)`, `apply.drop_project(...)`, `apply.replace_summary(...)`: pure, keep rank/budget/provenance, never touch hard facts.
- `FakeComposer.revise_bullet` is deterministic: SHORTER keeps the first sentence; EMPHASIZE moves the term's sentence first; REGENERATE/DIFFERENT_EXAMPLE rewrites from the first uncited-or-different block.

- [ ] Failing tests: the brief contains the text, the cited blocks and the move, and nothing else (so no user words can reach it); prompt strings contain no digits typed by hand (numbers come from constants); `test_regenerate_cache_hit_makes_no_call`; `test_a_revised_bullet_citing_an_unoffered_block_is_a_citation_violation` (feeds the real `verify_content`).
- [ ] Implement protocol methods, fake, Claude client (same error handling as `write_position`), prompts, keys, cache. Bump `REVISE_PROMPT_VERSION` only; `PROMPT_VERSION` stays 3.
- [ ] Commit.

**Gate A after Task 4:** show the six prompts and the brief for one bullet, printed from the fake. Prompt wording is the owner's to approve before anything calls it.

### Task 5: `revise_cv` and `undo_cv` (service)

**Files:** create `compose/revise/run.py`, `service/revise.py`; modify `service/__init__.py`, `service/deps.py`, `config.py`; tests `test_service_revise.py`, `test_revise_run.py`.

**Interfaces:**
- `revise_cv(plan_key: str, revision: Revision, *, profile: Profile, evidence: dict[str, Evidence], deps: Deps) -> RevisedCv`
- `RevisedCv(version: int, pdf: bytes, content: CvContent, revision: Revision, reused: bool)`
- `undo_cv(plan_key: str, *, deps: Deps) -> StoredCv` (one step: `checkout(current - 1)`; raises `RevisionRefused` at v1)
- `available_moves(plan_key, *, profile, evidence, deps) -> Moves` (allowed per target, suggestions, greyed terms; no model call)
- `RevisionRefused(CompositionError)` so `USER_ERRORS` already covers it; messages are one plain line each (cap reached, nothing to undo, won't fit on one page, would leave `<requirement>` unanswered, stored before revisions existed, term not allowed).

`DIFFERENT_EXAMPLE` candidates: embed the requirement text, `deps.store.search(..., profile_id=profile.profile_id)`, keep blocks of the same position not already cited, best score first; code picks, the model only writes.

Order inside `revise_cv`: count versions vs `MAX_REVISIONS_PER_CV` -> reject -> load `current` -> term check -> composer or code path (DROP is pure code, no model call) -> `verify_content` -> `render_to_fit` (trim loop) -> refuse if any violation -> `CvStore.put` -> return. Nothing is written until every check has passed.

- [ ] Failing tests, each docstring naming the wrong implementation it catches: the review-focus cases above, plus `test_a_refused_revision_leaves_current_where_it_was`, `test_undo_does_not_count_toward_the_cap`, `test_drop_makes_no_model_call`.
- [ ] Implement. Commit.

**Gate B after Task 5:** the first path that stores a revised CV. Show a revise, an undo and a refusal running against the example profile.

### Task 6: CLI `moves`, `revise`, `plan_key` on `cv`

**Files:** create `cli/revise.py`; modify `cli/cv.py`, `cli/__init__.py`; test `test_cli_revise.py`.

- [ ] `cv` prints `plan_key  <hash>` beside `wrote ...`.
- [ ] `moves <plan_key>`: table of targets, allowed moves, suggestions, greyed terms with reasons.
- [ ] `revise <plan_key> --target bullet:northwind:2 --move shorter [--term graphql] [--out PATH]`, `--undo`. Target syntax: `summary`, `bullet:<position_id>:<index>`, `project:<project_id>`. Writes the new PDF, prints the version.
- [ ] Failing CLI tests with `--fake --in-memory --data-dir ../data/example`: an illegal pair exits non-zero with one line; `--undo` after one revise restores the first PDF's bytes.
- [ ] Commit.

### Task 7: Eval and docs

- [ ] New `cli/_eval_revise.py` (not `_eval_cv.py`, which stays unmigrated and untouched), called from `eval --cv`, asserts: every legal move on the example CV yields a one-page, fully-cited result (fake composer); a second identical move is a cache hit.
- [ ] README: one short "Revising a CV" example using `data/example/`; CLAUDE.md commands list and structure line (`compose/revise/`); spec "Left to the builder" items filled. Check each, edit only what the change made wrong.
- [ ] Gate: full `pytest && ruff check . && ruff format --check . && mypy`, then the rendered-CV check from `workflow.md` and open the revised PDF. Show, wait.

## Deviations from the spec (raise at the gate)

0. `job` target and `SWAP_PROJECT` deferred.
1. Provenance stored on `CvBullet` and the role on `CvManifest` rather than as a fifth file.
2. `revise_cv` takes loaded profile and evidence instead of a profile id, matching slice 2.
3. Two protocol methods (`revise_bullet`, `revise_summary`) instead of one per move: the move is an argument, the prompt is chosen from a table.
4. DROP runs no model call at all.

## Decisions (from the owner's answers)

1. Provenance on `CvBullet`; no defaults, so older stored CVs are a miss and recompute once.
2. The role travels in `CvManifest`, so a revision does not depend on `.cache/roles`. A posting is not private career data, and the manifest is already read with the CV. (Recommended by me; owner asked for help.)
3. Stale summary: leave it, run `verify_summary` on the new bullets, rewrite it only when that fails. Costs one call only in the failing case.
4. `DIFFERENT_EXAMPLE` candidates come from a scoped store search, not a stored `FitReport`.
5. `SWAP_PROJECT` deferred. A project can only be dropped in v1. `project_order` is not stored, and a swap that silently re-ranks could differ from what the user saw.
6. `job` target cut. Bullet moves cover it; job-level EMPHASIZE would cost one call per bullet and REGENERATE rewrites a whole position the user wanted only nudged.
7. The cap counts every version of one `plan_key`, abandoned branches included. Undo is not counted.
8. Slice 2b is not part of this slice. Revise evals live in a new file and leave `_eval_cv.py` alone. Whether to migrate it stays open for later.
9. Two gates: A after Task 4, B after Task 5, plus the final one after Task 7.
