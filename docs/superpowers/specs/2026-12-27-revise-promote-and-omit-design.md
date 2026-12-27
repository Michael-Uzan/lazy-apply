# Revise: promote a link-line project, omit a summary phrase

Bug #9(c). Status: draft, awaiting owner approval. Nothing is built.

## Intent

A finished CV sometimes needs two fixes that the revise menu cannot make today. Both came
from a real CV: a project (Hlid) sat on the link line when the owner wanted it as a full
entry, and the summary named a technology (Google Cloud Platform) the owner did not want
headlined. The only recourse was to regenerate and hope.

Two new moves, from the same closed menu as every other move:

1. **`PROMOTE`** on a project target: a project on the link line becomes a full entry with
   bullets. The weakest other lines give way, by the same trim order the first build used.
2. **`OMIT`** on the summary: one phrase, chosen from a list code builds, is rewritten out.

## Goals

- Both moves go through the existing machinery: `ALLOWED_MOVES`, `available_moves`,
  `revise_content`, the service's render and fit, versioning and undo. No second path.
- Every check a first draft gets applies to promoted bullets. Nothing the model writes is
  trusted because it arrived by revision.
- A move that is offered is a move that works on the page it was offered for (the
  `eval --cv` loop already asserts this for every move).

## Non-goals

- Adding a bullet to a project that is already a full entry. (A different move.)
- Demoting a full project to the link line. `DROP` plus the trim already covers the effect.
- Free-text steering. `term` stays the only string, and it comes from a code-built list.
- Letting the user pick what gives way. Decided: automatic, by trim order.

## Anti-goals

- A promote that quietly trims the promoted project back out. That is the #9 bug in a new
  place, and a promote that does it is a failure even if every test is green.
- A summary rewrite that keeps the phrase, or that the user cannot tell failed.
- A refusal that leaves the stored CV changed. Refusals are `RevisionRefused`, as now.

## Constraints

- `domain/` stays pure types. Prompt text only in `prompts.py`; numbers in `config.py` or a
  documented constant; a new prompt constant goes in a `compose/fingerprints.py` group (a
  test fails until it does).
- Files stay under ~200 lines of logic. `compose/revise/run.py` is already 336 lines, so the
  new work goes in new modules (`promote.py`, `omit.py`), not into `run.py`.
- Tests offline with `FakeComposer`, written first, built on `data/example`.

## Approaches considered

**Promote.**
- A. New move on the project target; composer writes bullets through the first-draft path
  (`write_position`) with every first-draft check; `_fit` trims others, with the promoted
  lines protected from the trim. **Chosen.** Costs one model call and a small `trim` change.
- B. Promote with only the project's first line. Cheaper and fits more easily, but a thin
  entry beside full ones. Rejected.
- C. Reuse `revise_bullet`. Built to reword an existing line, not to write one from nothing.
  Rejected.

**Omit.**
- A. Model rewrites the summary without the phrase; the phrase is checked absent. **Chosen.**
- B. Plain string cut. Exact and free, but leaves broken grammar. Rejected.

**What gives way on a full page** (promote): refuse, trim automatically, or let the user name
it. **Trim automatically**, chosen by the owner.

## Design

### Promote

- `Move.PROMOTE`, allowed on `TargetKind.PROJECT`. Whether a project target takes `DROP`
  (on the page) or `PROMOTE` (on the link line) is decided by where the project is, in
  `available_moves` and again in `revise_content`, which refuses the wrong pairing in a
  sentence ("X is already a full entry").
- **Finding a link-line project.** A `more_projects` entry has no bullets, so
  `locate.entry_position` cannot name its position. A new `locate.link_position` maps the
  entry's label to a position id through the project blocks in `evidence` and
  `position_plan(...).label`, the same label `link_entries` wrote. A label that matches no
  project is not a target.
- **Writing.** Code picks the project's blocks (all of them, capped at the project bullet
  maximum the first build uses) and builds the `PositionPlan`; `composer.write_position`
  writes the bullets. They pass `verify_content` and `verify_offered` with the project's own
  blocks as the offered set, so a promoted bullet cannot cite another employer's story.
- **Placing.** `apply.promote_project` removes the entry from `more_projects` and appends the
  full entry to `projects`.
- **Fitting.** `_fit` is given the promoted bullets as `keep`. `trim_once` and `_spare` skip
  anything in `keep`. Everything else trims as the first build did. If no spare line is left
  and the page still overflows, `render_to_fit` returns violations and the service refuses
  with "that will not lay out on one page". `require_covered` still protects must-haves.
- **Offered when:** the project is on the link line and has evidence blocks. Whether it fits
  is known only after the call, so a refusal at runtime is legal; the eval loop uses the
  example data, where it must succeed.

### Omit

- `Move.OMIT`, allowed on `TargetKind.SUMMARY`, takes a `term` like `EMPHASIZE`. The
  validator becomes "a term move takes a term and no other move does" over one named set,
  `TERM_MOVES = {EMPHASIZE, OMIT}`.
- **The phrase list** (`terms.omit_terms`): vocabulary entries (evidence tags and profile
  skills, already in `compose.vocab`) that appear in the *model's part* of the summary. The
  declared opening is code's words and is never offered. Multi-word entries count whole, so
  "Google Cloud Platform" is one phrase.
- **Rewrite:** `composer.revise_summary(Move.OMIT, term=...)`. The result goes through
  `verify_summary` as now, plus one new check in `compose/verify/`: the folded phrase is
  absent from the answer. A rewrite that keeps it is `RevisionRefused`.
- **Bullets are untouched.** Omit changes the summary and nothing else. If the phrase also
  appears in a bullet, it stays there; the owner asked about the summary.

### Both

- `available_moves` lists the new targets and moves; `service/moves.py` gains link-line
  project targets. The TUI review screen and the CLI `moves` command render whatever
  `available_moves` returns, so they need a label for each new move and no new logic.
- Cache keys already carry `move` and `term`; `PROMOTE` has no revise cache (the bullets
  come from `write_position`, whose own cache keys by position), so the builder decides
  whether promoted bullets are cached under the existing position key.

## Calls I made (check these)

1. Promoted project appended at the end of `projects`, not re-sorted by `project_order`.
2. Omit offers vocabulary phrases found in the summary, not arbitrary substrings.
3. Omit leaves bullets alone, even if they name the phrase.
4. `keep` is a set of bullet texts, matching how `covers` is already keyed.
5. New logic in new modules because `run.py` is over the ceiling.

## Left to the builder

- How `PositionPlan` for a link-line project gets its requirement ids, since a first draft
  gets them from retrieval and a revision has no pack. If code cannot map blocks to the
  role's requirements without the store, the fallback is the `other_blocks` injection point
  `Materials` already has. **This is the main unknown. Settle it with a short spike before
  the plan is fixed.**
- Whether promoted bullets are cached, and under which key.
- The wording of the two prompts and the labels in the TUI.

## Tests (each docstring names the wrong implementation it catches)

- Promoted bullets are not the trim's first victim: a full page ends with the project on it.
- A promote on a page that cannot fit refuses and leaves the stored version unchanged.
- A promoted bullet citing another position's block is refused.
- `PROMOTE` on a full entry and `DROP` on a link-line project are refused with a sentence.
- Omit: a rewrite that keeps the phrase is refused; the opening is never offered as a phrase;
  a multi-word phrase is offered whole.
- `available_moves` offers `PROMOTE` only for link-line projects with evidence.
- `eval --cv` accepts every newly offered move on `data/example`.
