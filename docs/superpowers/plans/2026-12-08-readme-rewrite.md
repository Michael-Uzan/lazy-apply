# README Rewrite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the 849-line README with a short, human one, and move the deep content to
`docs/how-it-works.md` without losing a word of it.

**Architecture:** Two markdown files. The deep dive is cut from the current README first, so
the new README can only link to text that already exists. No code changes.

**Tech Stack:** GitHub-flavoured markdown, `<picture>` light and dark diagram pairs.

**Spec:** `docs/superpowers/specs/2026-12-08-readme-rewrite-design.md`

## Global Constraints

- README is ~120–150 lines.
- All three diagrams (`setup`, `check`, `compose`) stay in the README as light and dark `<picture>` pairs.
- No new claims: every number and every output block is copied from the current README.
- No code, config or diagram changes.
- Examples use `data/example/` only. Nothing from `data/michael/`.
- Stage files explicitly. Never `git add -A`.

## Review Focus

- Image paths in `docs/how-it-works.md` must be relative to `docs/`, so `diagrams/…` and not `docs/diagrams/…`, or they render broken.
- The "Run it" commands must work exactly as written from `core/`. A keyless reader runs the `--fake --in-memory` line first.
- The verdict thresholds in the README must match `config.py` (0.60 / 0.80 / 70).
- macOS users hit the Pango install before anything else, so it stays in "Run it" as one line.
- Nothing may be lost in the move: every `##`/`###` heading of the old README is either in the new README or in `how-it-works.md`.

---

### Task 1: Move the deep content to `docs/how-it-works.md`

**Files:**
- Create: `docs/how-it-works.md`

- [ ] **Step 1:** Copy these old README sections verbatim, in order, under the title
  `# How it works — the deep dive`: the WeasyPrint/Arial caveat paragraphs from Quickstart,
  Repository layout notes, Evidence format, Profile, What lands in Qdrant, Reading a job
  posting, Retrieving evidence, The verdict (rationale parts: "Why the verdict is not the
  model's to make"), Measuring it (all subsections), Phase 2 (Measured, `eval --cv` table,
  Not built on purpose). Rewrite `docs/diagrams/` → `diagrams/` and `docs/phase-*` → `phase-*`.
- [ ] **Step 2: Verify nothing is lost**

Run: `git show origin/main:README.md | grep '^##' ` and check each heading against
`grep '^#' README.md docs/how-it-works.md` once Task 2 is done.
Expected: every old heading has a home.

### Task 2: Write the new README

**Files:**
- Modify: `README.md` (full replacement)

- [ ] **Step 1:** Write the sections in this order: pitch + 3 bullets · How it works (3 diagrams)
  · Stack table (tool | job) · Run it · Example (strong-match GENERATE, bad-match SKIP output) ·
  The verdict (points table, verdict table) · The CV (checks table, cold/warm table) · Layout ·
  "Deep dive → docs/how-it-works.md" · License.
- [ ] **Step 2: Check length and thresholds**

Run: `wc -l README.md && grep -n 'GENERATE_\|SKIP_\|BORDERLINE\|0\.6\|0\.8' core/src/lazyapply_core/config.py`
Expected: 120–150 lines. Thresholds in the README match config.

### Task 3: Verify the commands and the render, then gate

- [ ] **Step 1: Keyless run of the README's commands**

Run from `core/`:
`uv run lazyapply fit ../data/example/roles/strong-match.txt --fake --in-memory --data-dir ../data/example`
Expected: prints a verdict, exits 0.

- [ ] **Step 2: Preview the render** with `gh markdown-preview`, or by reading both files on the
  pushed branch: the diagrams load, and so do the tables.
- [ ] **Step 3: Gate.** Show the owner both files. Wait for approval. Then:

```bash
git add README.md docs/how-it-works.md docs/superpowers/specs/2026-12-08-readme-rewrite-design.md docs/superpowers/plans/2026-12-08-readme-rewrite.md
git commit -m "docs: rewrite README short, move deep dive to docs/how-it-works.md"
```

Push and open the PR only after approval. Never merge.
