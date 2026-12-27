# Revise: promote and omit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Two new revise moves: `PROMOTE` a link-line project to a full entry, `OMIT` a phrase from the summary.

**Architecture:** Both go through the closed menu (`ALLOWED_MOVES`), `available_moves`, `revise_content` and the service's render-and-fit. Promote reuses `floor.promote` and `Composer.write_position`, the pieces `fill.fill_projects` already composes, and protects its own lines from the trim with a new `keep` set. Omit is a new summary prompt plus a code-built phrase list and an absence check.

**Tech Stack:** Python 3.12, pydantic v2, pytest, ruff, mypy strict, Textual.

**Spec:** `docs/superpowers/specs/2026-12-27-revise-promote-and-omit-design.md`

## Global Constraints

- Prompt text only in `compose/revise_prompts.py`. No number inside a prompt string; format it in from a constant.
- A new prompt constant must feed exactly one group in `compose/fingerprints.py` (a test fails until it does). `REVISE_SUMMARY_SYSTEM` is already in `REVISE_TEXTS`, so a new entry there is hashed with no edit.
- Source files <= ~200 lines of logic; `compose/revise/run.py` is 336, so it gets only wiring. New logic in new modules.
- `domain/` imports no sibling package. Models are frozen. `from __future__ import annotations` first. One blank line before `return`; no logic inline in a `return`.
- Every test docstring names the wrong implementation it catches. Tests offline, fakes only, fixtures from `data/example` and the real code.
- No test touches the real home. Stage files explicitly; never `git add -A`. **No commit before the owner has seen each gate.**
- Before every gate: `cd core && uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.

## Deviations from the spec (raise at the gate)

1. **Omit's phrase list is built from evidence tags and `profile.stack`, matched whole in the summary**, not from `build_vocabulary`. That function returns single tokens, so "Google Cloud Platform" would never be one phrase.
2. **`trim_extra` must honour `keep` too.** Promoted lines carry `FILL_RANK` (that is what `floor.promote` writes), which `trim_extra` removes first and uncounted. Protecting only `trim_once` would trim the project straight back out.
3. **No cache for promoted bullets.** One model call per promote; the bullet cache's key and write path stay untouched.
4. `TargetMoves` gains `phrases: tuple[str, ...] = ()` for what `OMIT` may be given, because `terms` is already `EMPHASIZE`'s list.

## Review Focus

- Promote when the project's blocks make the composer write a line a first draft would refuse (claims, numbers): refused, stored CV unchanged. (Task 5)
- Two link-line projects with the same label: the label cannot name one position, so neither is offered `PROMOTE`. (Task 3)
- The phrase appears only in the code-written opening, or in a different case or accent ("Google cloud platform", "Pokédex"): not offered / still found. (Task 4)
- Promote then undo returns the project to the link line, not to nowhere. (Task 6)
- A promote that leaves no spare line and still overflows: refused with the layout sentence, the revision count not spent. (Task 6)

## File Structure

| File | Change |
|---|---|
| `domain/revision.py` | `Move.PROMOTE`, `Move.OMIT`, `TERM_MOVES`, menu rows, validator |
| `compose/render/trim.py`, `compose/render/loop.py` | `keep` through `trim_once`, `trim_extra`, `_weakest`, `_spare`, `render_to_fit` |
| `compose/revise/locate.py`, `compose/revise/apply.py` | `link_position`, `promote_project` |
| `compose/revise/terms.py` | `omit_phrases` |
| `compose/verify/omitted.py` (new) | the phrase-is-gone check |
| `compose/revise_prompts.py`, `compose/fake.py` | `OMIT` summary prompt and fake answer |
| `compose/revise/omit.py` (new), `compose/revise/promote.py` (new) | the two moves; `run.py` only dispatches |
| `service/revise.py`, `service/moves.py` | pass `keep` to the fit; offer the new moves |
| `tui/review/detail.py`, `tui/review/screen.py`, `tui/theme.py` | keys, colours, phrase picker |
| `cli/_eval_revise.py` | term for `OMIT` |

---

### Task 1: The menu knows both moves

**Files:** Modify `core/src/lazyapply_core/domain/revision.py`; Test `core/tests/test_domain_revision.py`.

**Interfaces:**
- Produces: `Move.PROMOTE = "promote"`, `Move.OMIT = "omit"`, `TERM_MOVES: frozenset[Move] = {EMPHASIZE, OMIT}`. `ALLOWED_MOVES[SUMMARY]` gains `OMIT`; `ALLOWED_MOVES[PROJECT]` becomes `{DROP, PROMOTE}`.

- [ ] **Step 1: Failing tests**
  - `test_omit_needs_a_term_and_promote_takes_none`: `Revision.parse("summary", "omit", None)` raises `ValueError`; `Revision.parse("summary", "omit", "Kubernetes").term == "Kubernetes"`; `Revision.parse("project:p", "promote", "x")` raises.
  - `test_omit_is_not_a_bullet_move`: `Revision.parse("bullet:p:0", "omit", "x")` raises. Catches a menu row added to the wrong kind.
  - `test_promote_is_a_project_move`: `Revision.parse("project:p", "promote", None).move is Move.PROMOTE`.
- [ ] **Step 2:** Run `uv run pytest tests/test_domain_revision.py -q`. Expected: FAIL (`'omit' is not a valid Move`).
- [ ] **Step 3:** Implement. Replace the validator's `Move.EMPHASIZE` test with `(self.move in TERM_MOVES) != (self.term is not None)`; message "a term move takes a term and no other move does". Update the module docstring's "Considered and left out" note only if it is now wrong.
- [ ] **Step 4:** Run the file: PASS. Then run the whole suite once: other tests that iterate `Move` (prompt tables, TUI keys, fake) now fail. Note each failure; Tasks 4 to 7 own them. Do not patch them here.

### Task 2: The trim can protect lines

**Files:** Modify `compose/render/trim.py`, `compose/render/loop.py`; Test `core/tests/test_trim.py`.

**Interfaces:**
- Produces: `trim_once(content, covers=None, *, linked=frozenset(), keep=frozenset()) -> CvContent | None`; `trim_extra(content, *, linked=frozenset(), keep=frozenset())`; `render_to_fit(profile, content, *, covers=None, keep=frozenset())`. `keep` is a `Collection[str]` of bullet texts, keyed like `covers`.

- [ ] **Step 1: Failing tests** (build content through the real fixtures used in `test_trim.py`)
  - `test_a_kept_fill_line_is_not_trimmed_first`: a page whose weakest line is a `FILL_RANK` bullet in `keep`; `trim_extra` returns `None` or cuts a different line; the kept text is still on the page. Catches protecting `trim_once` only.
  - `test_trim_once_skips_kept_lines`: same page, `trim_once(..., keep={text})` removes the next-weakest.
  - `test_nothing_spare_but_kept_returns_none`: only kept lines spare, result `None`.
  - `test_render_to_fit_never_cuts_a_kept_line`: use `render_to_fit` on an overflowing page; the kept text survives or violations are returned, never silently removed.
- [ ] **Step 2:** Run: FAIL (`unexpected keyword 'keep'`).
- [ ] **Step 3:** Thread `keep` through `_weakest` and `_spare` (`_spare` drops a bullet whose text is in `keep`; the newest-job floor loop is unchanged). `render_to_fit` passes it to both trim calls.
- [ ] **Step 4:** Run the file and `test_compose_fill.py`: PASS (default `keep` changes nothing).

### Task 3: Finding and promoting a link-line project on the page

**Files:** Modify `compose/revise/locate.py`, `compose/revise/apply.py`; Test `core/tests/test_revise_apply.py`.

**Interfaces:**
- Produces: `link_position(content: CvContent, evidence: Mapping[str, Evidence], position_id: str) -> int`, the index in `content.more_projects` whose label is that project's (`block.context or position_id` over its PROJECT blocks); raises `ValueError` if none, or if two link entries share the label. `promote_project(content: CvContent, entry: CvEntry, *, label: str) -> CvContent` removes the `more_projects` entry named `label` and appends `entry` to `projects`.

- [ ] **Step 1: Failing tests**
  - `test_a_link_line_project_is_found_by_its_label`: on `data/example` content with one link entry, `link_position` returns 0 for that project's position id.
  - `test_a_project_already_on_the_page_is_not_on_the_link_line`: raises `ValueError`.
  - `test_two_link_entries_with_one_label_name_no_position`: raises. Catches a first-match lookup that promotes the wrong project.
  - `test_promote_project_moves_the_entry_and_nothing_else`: `more_projects` loses one, `projects` gains the entry last, summary, experience and header unchanged.
- [ ] **Step 2:** Run: FAIL (not defined).
- [ ] **Step 3:** Implement both. No model, no render, same style as `drop_project`.
- [ ] **Step 4:** PASS.

### Task 4: Phrases a summary may drop, and the check that it did

**Files:** Modify `compose/revise/terms.py`; Create `compose/verify/omitted.py`; Test `core/tests/test_revise_terms.py`, `core/tests/test_verify_omitted.py`.

**Interfaces:**
- Produces: `omit_phrases(content: CvContent, *, evidence: Mapping[str, Evidence], profile: Profile, opening: str) -> tuple[str, ...]`: every evidence tag and `profile.stack` entry that appears (accent- and case-folded, whole words) in the model's part of the summary, sorted, deduplicated. `verify_omitted(text: str, phrase: str) -> tuple[Violation, ...]`: one `Violation(kind=ViolationKind.CLAIM, position_id="summary", detail=f"the summary still names {phrase!r}")` when the folded phrase is still in `text`, else `()`. (`CLAIM` because it is the prose-rule kind the summary checks already use; no new enum member.)

- [ ] **Step 1: Failing tests**
  - `test_a_multi_word_tag_is_one_phrase`: summary naming "Google Cloud Platform", tag of that name: the list holds it whole and not "Cloud".
  - `test_a_phrase_only_in_the_opening_is_not_offered`: opening names it, model part does not: absent from the list.
  - `test_matching_ignores_case_and_accents`: summary "pokédex", tag "Pokedex": offered.
  - `test_a_substring_of_another_word_is_not_a_phrase`: tag "Go", summary "Django": not offered.
  - `test_verify_omitted_flags_a_rewrite_that_kept_the_phrase` and `test_verify_omitted_passes_when_it_is_gone` (including a case change of the phrase in the text).
- [ ] **Step 2:** Run: FAIL.
- [ ] **Step 3:** Implement; fold with `compose.vocab.fold`; whole-word boundary by regex on the folded text.
- [ ] **Step 4:** PASS.

### Task 5: Omit, end to end on a stored page

**Files:** Create `compose/revise/omit.py`; Modify `compose/revise_prompts.py`, `compose/fake.py`, `compose/revise/run.py` (dispatch only); Test `core/tests/test_revise_run.py`, `core/tests/test_compose_fingerprints.py`, `core/tests/test_revise_composer.py`.

**Interfaces:**
- Consumes: Task 1 (`Move.OMIT`), Task 4 (`omit_phrases`, `verify_omitted`).
- Produces: `revise_omit(content: CvContent, term: str | None, m: Materials, work: _Work) -> Revised` in `omit.py` (move `_Work` and `_ask_summary` into a small shared module only if importing them from `run.py` would be circular; the dispatch in `run._revise_summary` calls it). `REVISE_SUMMARY_SYSTEM[Move.OMIT]` formatted with `SUMMARY_MAX_WORDS`; the prompt says to remove the term in `<emphasis>` entirely and keep the rest. `FakeComposer.revise_summary(Move.OMIT, term=...)` returns the text with the phrase removed (case-insensitive) and spaces tidied.

- [ ] **Step 1: Failing tests**
  - `test_omit_removes_the_phrase_and_changes_only_the_summary`: after `revise_content`, `summary` lacks the phrase; experience, projects, links equal the originals.
  - `test_omit_refuses_a_phrase_not_on_the_list` (`RevisionRefused`, sentence names the phrase). Catches skipping the list check.
  - `test_omit_refuses_a_rewrite_that_keeps_the_phrase`: use a stub composer returning the old text; stored page unchanged.
  - `test_omit_never_touches_the_declared_opening`.
  - Fingerprint test passes unchanged (the new prompt is in an existing group); add `test_changing_the_omit_prompt_changes_the_revise_fingerprint`.
  - Composer test: `ClaudeComposer` builds a request for `OMIT` with the term in `<emphasis>` (use the injected `client=` as the neighbouring tests do).
- [ ] **Step 2:** Run: FAIL.
- [ ] **Step 3:** Implement; reuse `_ask_summary`'s caching and `verify_summary`, adding `verify_omitted` on the answer. `_require_term` against `omit_phrases`.
- [ ] **Step 4:** Run the file, `test_revise_brief.py`, `test_revise_keys.py`: PASS.
- [ ] **Step 5 (gate):** full check, then `uv run lazyapply revise` is not runnable on the fake without Task 7; show the unit-test evidence and stop.

### Task 6: Promote, end to end on a stored page

**Files:** Create `compose/revise/promote.py`; Modify `compose/revise/run.py` (dispatch, and `Revised.keep`), `service/revise.py` (`_fit` takes `keep`); Test `core/tests/test_revise_promote.py`, `core/tests/test_service_revise.py`.

**Interfaces:**
- Consumes: Tasks 1, 2, 3; `floor.promote(plan, position_id, *, profile, evidence: tuple[Evidence, ...]) -> SelectionPlan`; `Composer.write_position`; `build_content`; `verify_content`; `verify_offered`.
- Produces: `revise_promote(content: CvContent, target: Target, m: Materials) -> Revised` in `promote.py`. It builds an empty `SelectionPlan(role_id=m.role.role_id, profile_version="")`, calls `promote` for `target.position_id`, takes `plan.positions[-1]`, writes it, builds the entry as `fill.fill_projects` does (`solo` plan, `build_content(solo, bullets=..., summary="")`), runs `verify_content` and `verify_offered` (offered = that project's own blocks), applies `promote_project`, then `_settle`. `Revised` gains `keep: frozenset[str] = frozenset()`: the promoted lines' texts. `service.revise._fit(..., keep=revised.keep)` passes it to `render_to_fit`.
- Refusals (`RevisionRefused`, one sentence each): project not on the link line ("X is already a full entry"), no evidence blocks, verification violations, ambiguous label.

- [ ] **Step 1: Failing tests** (through `service.revise_cv` for the fit ones, using `service_fixtures` and a role whose CV leaves a project on the link line)
  - `test_promote_puts_the_project_on_the_page_and_off_the_link_line`.
  - `test_promoted_bullets_survive_a_full_page`: page already full; after promote the project is on `projects` and some other, lower-ranked line is gone. Catches the #9 failure (promoted then trimmed back).
  - `test_promote_that_cannot_fit_refuses_and_leaves_the_store_alone`: version count and live pdf unchanged.
  - `test_promote_refuses_when_the_composer_writes_an_ungrounded_line` (stub composer citing an id outside the project).
  - `test_promote_on_a_full_entry_is_refused`.
  - `test_undo_after_promote_returns_the_project_to_the_link_line`.
  - `test_promote_keeps_every_must_have_the_page_answered` (`require_covered` still runs).
- [ ] **Step 2:** Run: FAIL.
- [ ] **Step 3:** Implement. `run.revise_content` dispatches `Move.PROMOTE` before the `DROP`-only project branch and refuses `DROP` on a link-line project with "X is only named on the link line".
- [ ] **Step 4:** Run the files, then the full suite: PASS.
- [ ] **Step 5 (gate):** full check; stop and show.

### Task 7: The menu offers them; the screens and eval carry them

**Files:** Modify `service/moves.py`, `tui/review/detail.py`, `tui/review/screen.py`, `tui/theme.py`, `cli/_eval_revise.py`; Test `core/tests/test_service_moves.py` (create if absent beside `test_service_revise.py`), the TUI review tests, `core/tests/test_eval_revise.py`.

**Interfaces:**
- Consumes: Tasks 3, 4, 6.
- Produces: `TargetMoves.phrases: tuple[str, ...] = ()`. `available_moves` adds a summary `OMIT` when `omit_phrases` is non-empty (phrases in `phrases`), and one `TargetMoves` per link-line project that has evidence and an unambiguous label (`target=Target(kind=PROJECT, position_id=...)`, `label` its name, `moves=(Move.PROMOTE,)`). `_entry_targets`' on-page project target keeps `DROP` only. `MOVE_KEYS` gets `PROMOTE: "p"`, `OMIT: "o"` (check neither collides with an existing binding); `PALETTE` gets `move-promote`, `move-omit`. `TermPicker` serves `OMIT` from `target.phrases`. `_eval_revise` passes `item.phrases[0]` for `OMIT`.

- [ ] **Step 1: Failing tests**
  - `test_promote_is_offered_only_for_link_line_projects_with_evidence`.
  - `test_omit_is_offered_only_when_the_summary_names_a_phrase`.
  - `test_a_project_on_the_page_is_offered_drop_not_promote`.
  - TUI: pressing the promote key on a link-line row calls the reviser with `Revision(target, PROMOTE)`; the omit key opens the picker with the phrases. Follow the existing review-screen test style.
  - `test_eval_accepts_every_offered_move_including_promote_and_omit` on `data/example` with the fake (existing eval test, extended): no entry in `refused`.
- [ ] **Step 2:** Run: FAIL.
- [ ] **Step 3:** Implement. Check `tui/review/rows.py` renders a target with no bullets; if link-line targets need a row kind, add the smallest one, with text through `markup=False` or `theme.styled` as `CLAUDE.md` requires.
- [ ] **Step 4:** Full check plus, from `core/`:
  `LAZYAPPLY_HOME=$(mktemp -d) uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --top-k 5 --data-dir ../data/example --out /tmp/check.pdf`, then `lazyapply moves <key>` and `lazyapply revise <key> --target project:<id> --move promote --fake` on a page with a link-line project, and open both PDFs. Run `uv run lazyapply eval --cv --fake` and confirm every offered move is accepted.
- [ ] **Step 5 (gate, final):** docs check per `workflow.md` step 7: README (likely none), `CLAUDE.md` (the `revise/` line), `.claude/rules/`. Update the spec's status line to "built", and record the four deviations in the PR body. Show the owner; stop for approval before any commit.
