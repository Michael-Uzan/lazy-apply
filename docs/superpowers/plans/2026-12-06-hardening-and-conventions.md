# Hardening and Conventions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. This repository's owner reviews every slice at a gate and merges every PR himself — do not dispatch subagents, and do not merge.

**Goal:** Commit the project's conventions, make spend visible before it happens, make retry behaviour a choice rather than an inherited default, and get `compose/graph.py` back under the line ceiling — all without changing a single rendered CV.

**Architecture:** Five independent workstreams across three PRs. One is prose and configuration (`.claude/`), one is a pure file split with no behaviour change, and three are small code changes behind new `config.py` settings that default to today's behaviour. Nothing here touches a prompt's wording, a cache key, a verdict threshold or the template.

**Tech Stack:** Python 3.12, uv workspace, pydantic v2 / pydantic-settings, typer, LangGraph, pytest, ruff, mypy (strict), `gh`, Claude Code hooks (`jq` required).

**Spec:** `docs/superpowers/specs/2026-12-06-hardening-and-conventions-design.md`

## Global Constraints

- **Source files ≤ ~200 lines.** Split by responsibility before they sprawl.
- **TDD on pure logic.** Write the failing test, run it, watch it fail for the right reason, then implement.
- **Every test docstring names the wrong implementation it would catch.** This is universal in `core/tests/` and is non-negotiable.
- **Comments are sparse and short**, and explain a non-obvious *why*. Module docstrings carry the design argument.
- `from __future__ import annotations` at the top of every new module.
- **Never commit or push to `main`. Never merge.** One branch and one PR per task group, base `main`. The owner merges.
- **Stage explicitly, file by file. Never `git add -A` or `git add .`** — the owner edits configuration in parallel.
- **Commit and push only after the owner has approved at the review gate.** Write the code, run the checks, present the result, wait.
- Commit messages: Conventional Commits, ending with the attribution footer this session is configured with.
- Checks before every commit, run from `core/`: `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
- **Behavioural acceptance for Tasks 3–7:** from `core/`, `uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --in-memory --top-k 5 --data-dir ../data/example --out /tmp/after.pdf` must produce a byte-identical PDF to the one `main` produces today. There is no installed `lazyapply` binary; every command runs through uv.

## Dependency on PR 1

**Tasks 3 through 7 must not start until PR 1 (`feat/verification-layer`) is merged.** That PR carries slice 7, which is what grew `compose/graph.py` to 315 lines and added `verify`, `repair`, `after_verify`, `recheck_coverage` and `_bullets_of`. Branching before it merges would split a file that does not yet have the nodes Task 3 moves.

Tasks 1 and 2 (`.claude/`) touch no source file and may proceed immediately.

Check before starting Task 3:

```bash
git fetch origin && git log --oneline origin/main -1
# must show: 4a4f863 (or the merge commit containing it)
```

## File Structure

| File | Responsibility | Task |
|---|---|---|
| `CLAUDE.md` | create — what the project is, stack, tree, commands, links to rules | 1 |
| `.claude/rules/workflow.md` | create — branches, PRs, gates, the approval rule | 1 |
| `.claude/rules/code-style.md` | create — Python style, comments, file size | 1 |
| `.claude/rules/naming-structure.md` | create — module layout, where a constant lives | 1 |
| `.claude/rules/testing.md` | create — what gets a test, and what its docstring must say | 1 |
| `.claude/rules/data-privacy.md` | create — the real-data rule | 1 |
| `.claude/settings.json` | create — permissions + two hooks | 2 |
| `core/src/lazyapply_core/compose/nodes.py` | create — the eight node functions and `_bullets_of` | 3 |
| `core/src/lazyapply_core/compose/graph.py` | modify — keep `ComposeState`, `REPAIR_LIMIT`, `build_graph`, `after_verify`; drop the node bodies | 3 |
| `core/src/lazyapply_core/config.py` | modify — add `max_retries`, `request_timeout_s` | 4 |
| `core/src/lazyapply_core/compose/claude.py` | modify — `_build_client` takes the two settings | 4 |
| `core/src/lazyapply_core/evaluate/claude.py` | modify — same | 4 |
| `core/src/lazyapply_core/retrieve/claude.py` | modify — same | 4 |
| `core/src/lazyapply_core/embed/voyage.py` | modify — same | 4 |
| `core/src/lazyapply_core/compose/estimate.py` | create — `CostEstimate`, `estimate_cv_cost` | 5 |
| `core/src/lazyapply_core/compose/pipeline.py` | modify — plan once, estimate, gate, seed the graph | 6 |
| `core/src/lazyapply_core/compose/nodes.py` | modify — `select` skips a seeded plan | 6 |
| `core/src/lazyapply_core/cli/cv.py` | modify — `--max-spend`, print the estimate | 6 |
| `core/src/lazyapply_core/compose/prompts.py` | modify — add `RETRY_FEEDBACK` | 7 |
| `core/src/lazyapply_core/compose/claude.py` | modify — one retry on a schema failure | 7 |

Tests: `core/tests/test_compose_nodes.py` (new, Task 3), `core/tests/test_provider_clients.py` (new, Task 4), `core/tests/test_compose_estimate.py` (new, Task 5), `core/tests/test_cli_cv.py` (modify, Task 6), `core/tests/test_compose_claude.py` (modify, Task 7).

## PR grouping

| PR | Branch | Tasks | Base |
|---|---|---|---|
| 3 | `chore/claude-rules` | 1, 2 | `main` |
| 4 | `refactor/compose-graph-split` | 3 | `main`, after PR 1 merges |
| 5 | `feat/spend-guard` | 4, 5, 6, 7 | `main`, after PR 4 merges |

---

### Task 1: `CLAUDE.md` and the rule files

**Files:**
- Create: `CLAUDE.md`
- Create: `.claude/rules/workflow.md`
- Create: `.claude/rules/code-style.md`
- Create: `.claude/rules/naming-structure.md`
- Create: `.claude/rules/testing.md`
- Create: `.claude/rules/data-privacy.md`

**Interfaces:**
- Consumes: nothing.
- Produces: `.claude/rules/*.md` paths that `CLAUDE.md` links to and that Task 2's `settings.json` enforces mechanically.

No tests. These are documents, and the check is that every rule states something true of the tree today — verified in Step 7 by reading them against the code.

- [ ] **Step 1: Create the branch**

```bash
git fetch origin
git switch -c chore/claude-rules origin/main
```

- [ ] **Step 2: Write `CLAUDE.md`**

Short on purpose — it is always in context, so anything that can live in a linked rule does. Mirrors `../portfolio/CLAUDE.md`'s shape: what it is, stack, structure, commands, rules.

```markdown
# Lazy Apply

Register your career evidence once, then check yourself against any job posting: the system
decides whether you genuinely fit, explains why with citations, and writes a tailored one-page
CV when you do. A grounded RAG pipeline — retrieval decides candidacy, the model decides
sufficiency, and **code owns the verdict**. The same stance runs through CV composition: the
model writes prose, code owns every fact and the whole layout.

Phase 1 (fit engine) and Phase 2 (CV composer) are built. `api/` is Phase 3, `web/` is Phase 4.

## Stack

Python 3.12 · uv workspace · pydantic v2 + pydantic-settings · LangGraph · typer ·
Qdrant (vectors) · Voyage `voyage-3-lite` (embeddings) · Claude (`claude-opus-5` extraction,
`claude-haiku-4-5` judgment and composition) · WeasyPrint (PDF) · pytest · ruff · mypy (strict)

## Structure

```
core/src/lazyapply_core/
  config.py       settings, thresholds, model ids — every knob lives here
  domain/         pure types. Imports no sibling package, touches no network
  ingest/         evidence markdown -> blocks -> Evidence, profile loading
  embed/          Embedder protocol, Voyage client, content-hash cache
  store/          VectorStore protocol, Qdrant, in-memory
  retrieve/       role -> Requirement[] (cached), per-requirement search -> EvidencePack
  evaluate/       judge, verify grounding, compute the verdict in pure code
  compose/        the CV: plan -> quota -> compose -> verify -> render -> trim
    verify/       content checks, split by what they read
    render/       layout, measurement, the trim loop, WeasyPrint
  evals/          golden set, recall@k, MRR
  telemetry/      JSONL usage log, published prices, cost report
  cli/            typer commands
core/tests/       offline unit tests, fakes for every external service
data/             GITIGNORED real career data. data/example/ is committed and runnable
docs/             phase designs, superpowers/specs, superpowers/plans
```

## Commands

Run from `core/`:

```
uv run pytest                     the suite — offline, no key, sub-second
uv run ruff check .               lint
uv run ruff format --check .      formatting
uv run mypy                       strict, src only
```

The CLI, from the repo root:

```
uv run lazyapply ingest           parse, embed and upsert evidence
uv run lazyapply search "react"   semantic search over stored evidence
uv run lazyapply fit <role.txt>   the verdict, with citations and gaps
uv run lazyapply plan <role.txt>  what the composer would be asked to write, and the cache key
uv run lazyapply cv <role.txt>    render the tailored CV to PDF
uv run lazyapply eval             recall@k and MRR over the golden set
uv run lazyapply cost             spend, from the telemetry log
```

There is no installed `lazyapply` binary -- every command runs through uv, from `core/`. Add
`--fake` to any command that would call a model, `--in-memory` to skip Qdrant, and
`--data-dir ../data/example` to run against the committed sample. `uv run pytest && uv run ruff check . && uv run ruff
format --check . && uv run mypy` must pass before every commit.

## Rules

- [Data privacy](.claude/rules/data-privacy.md) — read this one first
- [Workflow](.claude/rules/workflow.md)
- [Code style](.claude/rules/code-style.md)
- [Naming & structure](.claude/rules/naming-structure.md)
- [Testing](.claude/rules/testing.md)

## api/ — Phase 3

Not scaffolded yet. FastAPI conventions go here when it lands.

## web/ — Phase 4

Not scaffolded yet. The frontend conventions in
`../portfolio/.claude/rules/` (`react-ui.md`, and the `src/consts/` + `src/types/` layout in
`naming-structure.md`) port across almost unchanged.
```

- [ ] **Step 3: Write `.claude/rules/data-privacy.md`**

First in the list because it is the one whose violation cannot be undone.

```markdown
# Data privacy

`data/` holds real career evidence and is gitignored. `.gitignore` enforces it:

```
/data/*
!/data/example/
```

- **`data/michael/` holds real contact details and real employment history.** It must never be
  committed, never be pasted into a document or a commit message, and never be sent anywhere
  other than the model call that needs it.
- `data/example/` is fictional, committed, and runnable. Every example in a README, a doc or a
  test uses it.
- Secrets live in `.env`. Never a default in `config.py`, never a literal in a test, never a
  value in telemetry.
- `usage.jsonl` records model, token counts, latency and cost. **Never prompt or response
  text** — the prompts carry the evidence, and the evidence is the private part.
- A test may never make a network call. Every external service has a fake.
```

- [ ] **Step 4: Write `.claude/rules/workflow.md`**

Ported from `../portfolio/.claude/rules/workflow.md`, adapted to Python and to this project's gates.

```markdown
# Workflow

## Branches

- **Never commit or push to `main`.** Every change lives on a branch cut from `origin/main`.
- Names: `feat/<topic>`, `fix/<topic>`, `chore/<topic>`, `refactor/<topic>`, `docs/<topic>`.
  kebab-case, short.
- Breaking change: same prefix plus `!` in the commit and PR title (`feat!: …`).

## Process

1. When asked to build something: say what you will do, get a yes, then create the branch.
2. Non-trivial work: a spec in `docs/superpowers/specs/`, a plan in `docs/superpowers/plans/`.
3. Write the failing test first for pure logic. Watch it fail for the right reason.
4. Before asking to commit, from `core/`:
   `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
   Anything touching the rendered CV: also, from `core/`,
   `uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --in-memory --top-k 5
   --data-dir ../data/example --out /tmp/check.pdf`, and open it.
5. **Show the result first and wait for approval.** Never commit or push before the owner has
   seen it. Iterate locally so there are no "add X, revert X" pairs in the history.
6. **Stage explicitly, file by file.** Never `git add -A` or `git add .` — the owner edits
   configuration in parallel, and staging everything commits his work by accident.
7. Before committing: check the diff against `CLAUDE.md` and `.claude/rules/`. Update what it
   made wrong, delete what is stale or now enforced by ruff, and add a rule only if it would
   have prevented a real mistake in this PR.
8. After approval: commit (Conventional Commits), push, open the PR.
9. **Never merge.** The owner merges.

## Review gates

This project is built slowly on purpose — it is a portfolio piece, and the owner intends to
understand every line. At each gate in the plan: stop, explain the code that was written, show
it running, and wait. Do not start the next slice on your own initiative.

## Pull requests

```bash
git push -u origin <branch>
gh pr create --base main --title "<type>: <summary>" --body "<body>"
```

- Title: Conventional Commit style.
- Body: one to three short bullets on what changed, a `.claude:` line (what changed there, or
  "no changes needed"), then one `Verified:` line naming the checks that ran. No essays.

## Do

- Keep source files ≤ ~200 lines; split by responsibility.
- Put every tunable number in `config.py`, or in a module constant with a docstring.
- Delete unused code, fields and exports rather than keeping them "for later".

## Don't

- Don't add a dependency without a reason in the PR description.
- Don't put a number inside a prompt string. A number in a prompt cannot be unit-tested, swept
  against the golden set, or explained to a user.
- Don't verify what you can make impossible. If the schema can simply have no field for a
  thing, that beats checking the thing afterwards.
```

- [ ] **Step 5: Write `.claude/rules/code-style.md`**

```markdown
# Code style

## Size

- Source files ≤ ~200 lines. Split before they sprawl. `compose/verify/` is the pattern: one
  module per thing that is checked, not one module called `checks.py`.

## Docstrings and comments

- **The module docstring carries the design argument** — why this module exists, what the
  alternative was, and what went wrong that made it necessary. This is the house style and the
  first thing a reviewer reads. Keep it honest: where a decision was wrong once, say so.
- Comments are sparse and short, and explain a non-obvious *why*. Never restate the code.
- A function docstring says what the function guarantees, not how it loops.

## Formatting

- `from __future__ import annotations` first in every module.
- One blank line before `return`, unless it opens the block.
- No logic inline in a `return`. Name the intermediate value.
- ruff owns the rest. Never hand-format; `uv run ruff format .` is the authority.

## Types

- pydantic v2 models are frozen (`ConfigDict(frozen=True)`). Change them with
  `model_copy(update={...})`.
- Every external service is a `Protocol` in its package's `base.py`, with one real
  implementation and one fake.
- mypy runs strict over `src`. A `type: ignore` needs a comment saying why the seam is wrong,
  not that the code is.

## Names

- Meaningful names. No single-letter identifiers outside `i`/`j` (indexes) and `x`/`y`
  (coordinates).
- A private helper is `_prefixed`. A module-level constant is `SCREAMING_SNAKE_CASE` and gets a
  docstring saying what it is and why that value.

## Prompts

- Prompt text lives only in a `prompts.py`. Nowhere else — there is a grep for this.
- Prompt *layout* lives in its own module beside it (`compose/brief.py`), because layout is the
  half worth unit-testing and prompt wording is tuned far more often than the code that sends it.
- Values a prompt needs are formatted in from a constant (`SUMMARY_MAX_WORDS`), so the cap in
  the text and the budget in the code cannot disagree.
```

- [ ] **Step 6: Write `.claude/rules/naming-structure.md` and `.claude/rules/testing.md`**

```markdown
# Naming & structure

## Package boundaries

- `domain/` imports nothing from a sibling package and touches no network. It is types only.
- `embed/`, `store/`, `retrieve/`, `evaluate/`, `compose/` each own one stage. A stage holds its
  own `base.py` protocol, its real client, its fake, its `prompts.py` and its `schema.py`.
- `config.py` holds every knob: thresholds, model ids, paths, limits.
- `telemetry/` is write-only from the rest of the system. Nothing reads it to make a decision.

## Splitting a module

- Split by **what the code reads**, not by severity or by layer. `compose/verify/` has
  `content.py` (reads ids), `prose.py` (reads text), `facts.py` (reads the plan and the profile)
  and `layout.py` (reads the rendered page).
- A graph or pipeline module holds wiring only. The nodes delegate to functions that are already
  unit-tested without the graph.

## Where a value lives

- A user might tune it → `config.py`.
- Only one module cares → a module constant beside it, with a docstring.
- It is a published fact that can go stale (a price, a model id) → `telemetry/pricing.py`, with
  the date it was checked.
- Never inside a prompt string.
```

```markdown
# Testing

- Pure logic is TDD'd. Write the test, run it, watch it fail for the right reason, then
  implement.
- **Every test docstring names the wrong implementation it would catch.** Not what the test
  does — what breaks if it is absent. A docstring that only restates the assertion is a test
  nobody can tell is still earning its place.
- The suite is offline, needs no API key, and runs in about ten seconds. A test that would make
  a network call is a test using the wrong seam: every client takes an injected `client=` for
  exactly this.
- Fakes, not mocks: `FakeEmbedder`, `InMemoryStore`, `FakeEvaluator`, `FakeComposer`. A fake
  exercises this project's own logic; a mock asserts on the mock.
- Cross-file fixtures are imported by bare module name. There is no `tests/__init__.py`, on
  purpose.
- Tests may run to ~300 lines; a test file is allowed to be longer than the module it covers.
```

- [ ] **Step 7: Check every rule against the tree**

Each claim must be true today. Run these and confirm:

```bash
cd core
grep -rn "tests/__init__.py" tests/ ; ls tests/__init__.py 2>&1   # must not exist
grep -rln "You are\|Rules:" src/ | sort                            # only */prompts.py
grep -c "frozen=True" src/lazyapply_core/domain/*.py | head
find src -name '*.py' | xargs wc -l | sort -rn | head -3           # note anything over 200
cd .. && grep -n "data" .gitignore                                 # /data/* and !/data/example/
```

Fix any rule that overstates. If `wc -l` shows a file over 200 lines other than
`compose/graph.py` (Task 3 fixes that one) and `cli/cv.py`, say so at the gate rather than
silently relaxing the rule.

- [ ] **Step 8: Stage explicitly and prepare the commit — do not run it yet**

```bash
git add CLAUDE.md .claude/rules/workflow.md .claude/rules/code-style.md \
        .claude/rules/naming-structure.md .claude/rules/testing.md \
        .claude/rules/data-privacy.md
git status --short
```

The commit happens in Task 2's gate, with `settings.json`, as one PR.

---

### Task 2: `.claude/settings.json` — the hooks that enforce the rules

**Files:**
- Create: `.claude/settings.json`

**Interfaces:**
- Consumes: the rules written in Task 1 — specifically "never commit on `main`" and "never `git add -A`".
- Produces: nothing other code reads.

A rule in a markdown file is a rule someone remembers. These two are the ones worth making mechanical, because forgetting either is unrecoverable: a commit on `main` has to be undone, and a `git add -A` commits the owner's parallel edits.

- [ ] **Step 1: Write `.claude/settings.json`**

`jq` is required, as it is in `../portfolio/.claude/settings.json`. `exit 2` on a `PreToolUse` hook blocks the call and returns stderr to the agent as feedback.

```json
{
  "permissions": {
    "allow": [
      "Bash(uv run pytest)",
      "Bash(uv run pytest:*)",
      "Bash(uv run ruff check .)",
      "Bash(uv run ruff format --check .)",
      "Bash(uv run ruff:*)",
      "Bash(uv run mypy)",
      "Bash(uv run mypy:*)",
      "Bash(git status:*)",
      "Bash(git diff:*)",
      "Bash(git log:*)"
    ]
  },
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "cmd=$(jq -r '.tool_input.command // empty'); branch=$(git -C \"$CLAUDE_PROJECT_DIR\" rev-parse --abbrev-ref HEAD 2>/dev/null); case \"$cmd\" in *'git add -A'*|*'git add .'*) echo 'refused: stage explicit paths, never -A or . (.claude/rules/workflow.md)' >&2; exit 2;; esac; case \"$cmd\" in *'git commit'*|*'git push'*|*'git merge'*) if [ \"$branch\" = main ]; then echo \"refused: HEAD is $branch. Branch first; the owner merges (.claude/rules/workflow.md)\" >&2; exit 2; fi;; esac; exit 0"
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Edit|Write|MultiEdit",
        "hooks": [
          {
            "type": "command",
            "command": "f=$(jq -r '.tool_input.file_path // empty'); case \"$f\" in *.py) cd \"$CLAUDE_PROJECT_DIR/core\" && uv run ruff format \"$f\" >&2 && uv run ruff check --fix \"$f\" >&2 || exit 2;; esac; exit 0"
          }
        ]
      }
    ]
  }
}
```

- [ ] **Step 2: Prove the `main` guard fires**

The hook only runs inside Claude Code, so test the shell logic directly against both branches.

```bash
cd /Users/looply/Documents/code-projects/lazy-apply
guard() {
  cmd="$1"; branch=$(git rev-parse --abbrev-ref HEAD)
  case "$cmd" in *'git add -A'*|*'git add .'*) echo "BLOCKED: add -A"; return 2;; esac
  case "$cmd" in *'git commit'*|*'git push'*|*'git merge'*)
    if [ "$branch" = main ]; then echo "BLOCKED: on main"; return 2; fi;; esac
  echo "allowed"; return 0
}
git switch main   && guard "git commit -m x"   # expect BLOCKED: on main
git switch main   && guard "git status"        # expect allowed
git switch chore/claude-rules && guard "git commit -m x"   # expect allowed
git switch chore/claude-rules && guard "git add -A"        # expect BLOCKED: add -A
```

Expected: `BLOCKED: on main`, `allowed`, `allowed`, `BLOCKED: add -A`. Confirm all four before moving on — a guard that blocks nothing is worse than no guard, because it is trusted.

- [ ] **Step 3: Prove the format hook is a no-op on clean files**

```bash
cd core && uv run ruff format src/lazyapply_core/config.py && uv run ruff check --fix src/lazyapply_core/config.py
```

Expected: `1 file left unchanged` and `All checks passed!`. If it reformats anything, the hook would have been fighting the committed formatting — stop and investigate rather than committing a hook that rewrites files on every edit.

- [ ] **Step 4: Verify `jq` is present, and say so at the gate if it is not**

```bash
command -v jq || echo "jq MISSING -- hooks will fail silently; install with: brew install jq"
```

- [ ] **Step 5: Run the checks**

```bash
cd core && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Expected: 735 passed, all clean. Nothing in this task touches `src/`, so a failure here means something unrelated is broken — report it rather than proceeding.

- [ ] **Step 6: REVIEW GATE — PR 3**

Stop. Walk the owner through:

1. `CLAUDE.md` — why it is short, and what the `api/`/`web/` sections are reserving.
2. `data-privacy.md` — the `usage.jsonl` rule, which is the one not already enforced by `.gitignore`.
3. `workflow.md` — read the approval rule and the explicit-staging rule aloud against what the hook does.
4. Run Step 2's four guard cases in front of him.
5. Anything Step 7 of Task 1 found overstated, and what was changed.

Then wait. **Do not commit until he approves.**

- [ ] **Step 7: After approval — commit, push, open PR 3**

```bash
git add .claude/settings.json
git status --short          # confirm: 7 files, nothing else
git commit -m "$(cat <<'EOF'
chore: commit the project's conventions, and hook two of them

Six rule files and a CLAUDE.md, ported from ../portfolio and adapted from
TypeScript to Python. Two rules become mechanical rather than remembered: a
PreToolUse hook refuses git commit/push/merge while HEAD is main, and refuses
git add -A, which would commit work the owner is editing in parallel. A
PostToolUse hook runs ruff format and ruff check --fix on every .py touched,
removing a round-trip that has cost a step several times.

data-privacy.md leads the list. It is the only rule whose violation cannot be
undone, and the one claim in it that .gitignore does not already enforce is
that usage.jsonl records token counts and never prompt text.

Requires jq, as portfolio's equivalent does.
EOF
)"
git push -u origin chore/claude-rules
gh pr create --base main --title "chore: commit the project's conventions, and hook two of them"
```

PR body: three bullets (rules ported, the two hooks, the `jq` requirement), a `.claude:` line saying this PR *is* the `.claude` change, and `Verified: 735 passed, ruff and mypy clean; both hook guards exercised against main and a branch`.

---

### Task 3: Split `compose/graph.py`

**Files:**
- Create: `core/src/lazyapply_core/compose/nodes.py`
- Modify: `core/src/lazyapply_core/compose/graph.py`
- Create: `core/tests/test_compose_nodes.py`

**Interfaces:**
- Consumes: `ComposeState` from `compose/graph.py`.
- Produces: `compose/nodes.py` exporting `select`, `compose_node`, `summarize_node`, `assemble`, `verify`, `repair`, `recheck_coverage` — each `(ComposeState) -> ComposeState`, with the two `*_node` functions being `(Composer) -> Callable[[ComposeState], ComposeState]`. `compose/graph.py` keeps `ComposeState`, `REPAIR_LIMIT`, `after_verify` and `build_graph(composer: Composer) -> Any`.

315 lines, against a ~200 ceiling, and slice 8 adds cache nodes to the same file. The wiring is what a reader opens first — it is the only thing that answers "what shape is this pipeline" — and today it is buried under 200 lines of node bodies.

`after_verify` stays with the wiring because it *is* wiring: it names edges. `_bullets_of` moves with `recheck_coverage`, its only caller.

**Import direction:** `nodes.py` imports `ComposeState` and `REPAIR_LIMIT` from `graph.py`; `graph.py` imports the node functions from `nodes.py`. That is a cycle. Avoid it by putting `ComposeState` and `REPAIR_LIMIT` in `graph.py` and having `nodes.py` import them — then `graph.py` importing `nodes` at the *bottom* of its imports still cycles. **So: `ComposeState` and `REPAIR_LIMIT` move to `nodes.py`, and `graph.py` imports them from there alongside the node functions.** One direction, no cycle. `graph.py` re-exports `ComposeState` and `REPAIR_LIMIT` so every existing import site keeps working.

- [ ] **Step 1: Confirm PR 1 is merged, then branch**

```bash
git fetch origin
git log --oneline origin/main -3     # must contain 4a4f863
git switch -c refactor/compose-graph-split origin/main
cd core && wc -l src/lazyapply_core/compose/graph.py    # must say 315
```

If `wc -l` says 190, PR 1 is not merged. Stop.

- [ ] **Step 2: Write the failing test**

Create `core/tests/test_compose_nodes.py`:

```python
"""The nodes live in their own module, and the graph still wires them.

A split that left a stale copy behind in ``graph.py`` would pass every
existing test -- they all go through ``build_graph``, which would keep calling
whichever copy it imported. These two assert the split actually happened.
"""

from lazyapply_core.compose import graph as graph_module
from lazyapply_core.compose import nodes


class TestTheSplit:
    def test_the_nodes_module_owns_the_node_functions(self) -> None:
        """Catches a split that copied the nodes into nodes.py but left them
        defined in graph.py too -- the graph would import its own stale copy
        and every behavioural test would still pass."""
        expected = {
            "select",
            "compose_node",
            "summarize_node",
            "assemble",
            "verify",
            "repair",
            "recheck_coverage",
        }

        assert expected <= set(vars(nodes))
        assert not expected & set(graph_module.__dict__.get("__annotations__", {}))
        for name in expected:
            assert getattr(graph_module, name).__module__ == nodes.__name__

    def test_graph_py_stays_wiring(self) -> None:
        """The reason for the split. Catches a later change that moves a node
        body back into graph.py, which is how it reached 315 lines the first
        time."""
        from pathlib import Path

        source = Path(graph_module.__file__).read_text()

        assert len(source.splitlines()) <= 120
```

- [ ] **Step 3: Run it and watch it fail**

```bash
cd core && uv run pytest tests/test_compose_nodes.py -v
```

Expected: `ModuleNotFoundError: No module named 'lazyapply_core.compose.nodes'`.

- [ ] **Step 4: Create `nodes.py` by moving, not retyping**

Move, verbatim, from `graph.py` into a new `compose/nodes.py`: the `ComposeState` class, `REPAIR_LIMIT`, and the functions `select`, `compose_node`, `summarize_node`, `assemble`, `render`, `verify`, `repair`, `recheck_coverage`, `_bullets_of` — with their docstrings unchanged. Retyping a docstring is how an argument gets quietly weakened.

`nodes.py` header:

```python
"""The graph's nodes. One per step of the pipeline.

Separated from ``graph.py`` so that module stays wiring: the shape of the
pipeline is what a reader opens first, and it was buried under two hundred
lines of node bodies.

Every node is thin on purpose. Each delegates to a function that is already
unit-tested without LangGraph -- ``build_plan``, ``build_content``,
``render_to_fit``, ``verify_content`` -- so the suite never needs a graph to
test the work, and this module never becomes the place the work lives.

``ComposeState`` and ``REPAIR_LIMIT`` live here rather than in ``graph.py``
for one reason: the import has to run one way. The nodes need the state type,
and the graph needs the nodes, so the state type goes with the nodes and
``graph.py`` re-exports both for the call sites that already import them from
there.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypedDict

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.compose.quota import apply_quota
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.compose.verify.content import verify_content
from lazyapply_core.compose.vocab import build_vocabulary
from lazyapply_core.domain import (
    CvContent,
    Evidence,
    FitReport,
    Profile,
    Role,
    SelectionPlan,
    Violation,
)
```

- [ ] **Step 5: Reduce `graph.py` to wiring**

Keep its existing module docstring unchanged — it is the argument for the graph's shape and still correct. Replace the imports and delete the moved bodies, leaving `after_verify` and `build_graph`:

```python
from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.nodes import (
    REPAIR_LIMIT,
    ComposeState,
    assemble,
    compose_node,
    recheck_coverage,
    render,
    repair,
    select,
    summarize_node,
    verify,
)

__all__ = ["REPAIR_LIMIT", "ComposeState", "build_graph"]
```

`build_graph` and `after_verify` keep their bodies and docstrings exactly as they are.

- [ ] **Step 6: Run the new test and the whole suite**

```bash
cd core && uv run pytest tests/test_compose_nodes.py -v && uv run pytest -q
```

Expected: the two new tests pass, and 737 passed overall (735 + 2). Any other failure is an import that needs updating — fix the import, never the test.

- [ ] **Step 7: Prove no behaviour changed**

```bash
cd /Users/looply/Documents/code-projects/lazy-apply
git stash
(cd core && uv run lazyapply cv ../data/example/roles/strong-match.txt \
  --fake --in-memory --top-k 5 --data-dir ../data/example --out /tmp/before.pdf)
git stash pop
(cd core && uv run lazyapply cv ../data/example/roles/strong-match.txt \
  --fake --in-memory --top-k 5 --data-dir ../data/example --out /tmp/after.pdf)
cmp /tmp/before.pdf /tmp/after.pdf && echo "IDENTICAL"
```

Expected: `IDENTICAL`. This is a pure move; a difference means something was retyped rather than moved.

- [ ] **Step 8: Checks, then the gate**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
cd .. && wc -l core/src/lazyapply_core/compose/graph.py core/src/lazyapply_core/compose/nodes.py
```

Expected: clean, `graph.py` around 100 lines, `nodes.py` around 215.

**REVIEW GATE — PR 4.** Show the owner the two line counts, the `IDENTICAL`, and why `after_verify` stayed with the wiring while `_bullets_of` moved. Note that `nodes.py` at ~215 lines is marginally over the ceiling and that slice 8's cache node will push it further — flag it as the next split rather than pre-splitting now. Then wait. After approval:

```bash
git add core/src/lazyapply_core/compose/nodes.py \
        core/src/lazyapply_core/compose/graph.py \
        core/tests/test_compose_nodes.py
git status --short
git commit -m "refactor(compose): graph.py is wiring, nodes.py is nodes"
git push -u origin refactor/compose-graph-split
gh pr create --base main --title "refactor(compose): graph.py is wiring, nodes.py is nodes"
```

---

### Task 4: Retries and timeouts we chose

**Files:**
- Modify: `core/src/lazyapply_core/config.py`
- Modify: `core/src/lazyapply_core/compose/claude.py:_build_client`
- Modify: `core/src/lazyapply_core/evaluate/claude.py:_build_client`
- Modify: `core/src/lazyapply_core/retrieve/claude.py:_build_client`
- Modify: `core/src/lazyapply_core/embed/voyage.py:_build_client`
- Create: `core/tests/test_provider_clients.py`

**Interfaces:**
- Consumes: `Settings` from `config.py`.
- Produces: `Settings.max_retries: int` and `Settings.request_timeout_s: float`; each `_build_client(api_key: str | None, *, max_retries: int, request_timeout_s: float) -> Any`. Each class's `__init__` gains `max_retries: int = DEFAULT_MAX_RETRIES` and `request_timeout_s: float = DEFAULT_REQUEST_TIMEOUT_S`, passed through to `_build_client` only when `client` is not injected.

All four clients are built with an API key and nothing else, so the Anthropic SDK's default of two retries applies — a behaviour we neither chose nor record. `telemetry/report.py:9` already notes a rate-limited retry skewing median latency, which means this has happened with no trace of it.

We take the explicit bound. We do **not** hand-write a backoff loop: both SDKs already implement exponential backoff with jitter and honour `Retry-After`, and replacing that with our own would be more code doing the same job slightly worse.

- [ ] **Step 1: Branch**

```bash
git fetch origin && git switch -c feat/spend-guard origin/main
```

- [ ] **Step 2: Write the failing test**

Create `core/tests/test_provider_clients.py`:

```python
"""Every provider client is built with retry and timeout we chose.

Without these, the Anthropic SDK's default of two retries applies silently.
That default is not wrong -- inheriting it without knowing is. These tests
catch a client constructed with an API key and nothing else, which is how all
four were built before this.
"""

from typing import Any

import pytest

from lazyapply_core.compose import claude as compose_claude
from lazyapply_core.config import Settings
from lazyapply_core.embed import voyage
from lazyapply_core.evaluate import claude as evaluate_claude
from lazyapply_core.retrieve import claude as retrieve_claude


class Spy:
    """Records the kwargs an SDK constructor was called with."""

    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}

    def __call__(self, **kwargs: Any) -> object:
        self.kwargs = kwargs
        return object()


@pytest.mark.parametrize(
    ("module", "sdk_module", "sdk_attr"),
    [
        (compose_claude, "anthropic", "Anthropic"),
        (evaluate_claude, "anthropic", "Anthropic"),
        (retrieve_claude, "anthropic", "Anthropic"),
        (voyage, "voyageai", "Client"),
    ],
)
def test_the_client_is_built_with_retries_and_a_timeout(
    module: Any, sdk_module: str, sdk_attr: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a _build_client that passes only the API key, which is how
    every one of these was written before -- leaving the SDK's own default of
    two retries in force, unrecorded and unchosen."""
    import importlib

    sdk = importlib.import_module(sdk_module)
    spy = Spy()
    monkeypatch.setattr(sdk, sdk_attr, spy)

    module._build_client("test-key", max_retries=7, request_timeout_s=11.0)

    assert spy.kwargs["max_retries"] == 7
    assert spy.kwargs["timeout"] == 11.0


def test_the_settings_carry_both_values() -> None:
    """Catches values hard-coded at the call sites. A retry count that cannot
    be changed without editing four files is not configuration."""
    settings = Settings()

    assert settings.max_retries >= 1
    assert settings.request_timeout_s > 0
```

- [ ] **Step 3: Run it and watch it fail**

```bash
cd core && uv run pytest tests/test_provider_clients.py -v
```

Expected: `TypeError: _build_client() got an unexpected keyword argument 'max_retries'` on the four parametrised cases, and `AttributeError: 'Settings' object has no attribute 'max_retries'` on the last.

- [ ] **Step 4: Add the settings**

In `config.py`, inside `Settings`, after the `embedding_model`/`composition_model` block:

```python
    # --- Provider behaviour -------------------------------------------------
    max_retries: int = 5
    """Retries per request, passed to every provider client.

    The Anthropic SDK's own default is 2. That is a reasonable number and not
    the point: inheriting it means a rate-limited run and a slow run look
    identical in the cost report, and nothing in this repo said what the
    policy was. The SDKs still own the backoff -- both do exponential backoff
    with jitter and honour ``Retry-After``, which is not worth rewriting.
    """

    request_timeout_s: float = 60.0
    """Per-request timeout. One composition call writes at most
    ``MAX_OUTPUT_TOKENS`` of prose, so a minute is generous; without a value
    here a hung connection hangs the command.
    """
```

- [ ] **Step 5: Change the four `_build_client` functions**

Each gains the two keyword-only parameters and passes them through. `compose/claude.py`:

```python
DEFAULT_MAX_RETRIES = 5
"""Mirrors ``Settings.max_retries``, for the paths that build a client
without settings in hand (a direct instantiation in a test or a script)."""

DEFAULT_REQUEST_TIMEOUT_S = 60.0


def _build_client(api_key: str | None, *, max_retries: int, request_timeout_s: float) -> Any:
    if not api_key:
        raise CompositionError("ANTHROPIC_API_KEY is not set; add it to .env")

    import anthropic

    return anthropic.Anthropic(
        api_key=api_key, max_retries=max_retries, timeout=request_timeout_s
    )
```

`evaluate/claude.py` and `retrieve/claude.py` are the same with `EvaluationError` / `ExtractionError`. `embed/voyage.py`:

```python
def _build_client(api_key: str | None, *, max_retries: int, request_timeout_s: float) -> Any:
    if not api_key:
        raise ValueError("VOYAGE_API_KEY is not set; add it to .env")

    import voyageai

    # The SDK has no explicit __all__, so mypy cannot see Client.
    return voyageai.Client(  # type: ignore[attr-defined]
        api_key=api_key, max_retries=max_retries, timeout=request_timeout_s
    )
```

- [ ] **Step 6: Thread them through each `__init__`**

In all four classes, add the two parameters and pass them on. `ClaudeComposer`:

```python
        max_retries: int = DEFAULT_MAX_RETRIES,
        request_timeout_s: float = DEFAULT_REQUEST_TIMEOUT_S,
```

and:

```python
        self._client = (
            client
            if client is not None
            else _build_client(
                api_key, max_retries=max_retries, request_timeout_s=request_timeout_s
            )
        )
```

Then find each builder that constructs these from settings and pass the values:

```bash
cd core && grep -rn "ClaudeComposer(\|ClaudeEvaluator(\|ClaudeExtractor(\|VoyageEmbedder(" src/
```

Each call site that has a `Settings` passes `max_retries=settings.max_retries, request_timeout_s=settings.request_timeout_s`.

- [ ] **Step 7: Run the tests**

```bash
cd core && uv run pytest tests/test_provider_clients.py -v && uv run pytest -q
```

Expected: 5 new tests pass; 742 passed overall (735 + 2 from Task 3 + 5 here).

---

### Task 5: `estimate_cv_cost` — what a CV will cost, before it costs it

**Files:**
- Create: `core/src/lazyapply_core/compose/estimate.py`
- Create: `core/tests/test_compose_estimate.py`

**Interfaces:**
- Consumes: `render_position` and `render_summary` from `compose/brief.py`, `estimate_tokens` from `embed/tokens.py`, `cost_usd` and `UnknownModelError` from `telemetry/pricing.py`, `MAX_OUTPUT_TOKENS` from `compose/claude.py`.
- Produces: `CostEstimate` (frozen dataclass with `calls: int`, `input_tokens: int`, `output_tokens: int`, `worst_case_usd: float`) and `estimate_cv_cost(plan: SelectionPlan, *, evidence: Mapping[str, Evidence], role: Role, profile: Profile, model: str) -> CostEstimate`.

Worst case only — one number, not a range. A "typical" figure needs an output-length multiplier nobody has measured, and a gate wants the bound rather than the guess.

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_compose_estimate.py`:

```python
"""What a CV will cost, computed before anything is spent.

Pure arithmetic over the plan, so it is testable with no API call -- the same
property that makes ``verdict.py`` worth having as code rather than as a
prompt.
"""

from typing import Any

import pytest

from lazyapply_core.compose.estimate import estimate_cv_cost
from lazyapply_core.telemetry.pricing import UnknownModelError


def run(fixtures: dict[str, Any], *, model: str = "claude-haiku-4-5") -> Any:
    return estimate_cv_cost(
        fixtures["plan"],
        evidence=fixtures["by_id"],
        role=fixtures["role"],
        profile=fixtures["profile"],
        model=model,
    )


class TestTheCallCount:
    def test_one_call_per_position_plus_the_summary(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """The composer makes n+1 calls: one per position, one summary.
        Catches an estimate that counts positions and forgets the summary --
        which on a two-position CV would under-report by a third."""
        estimate = run(content_fixtures)

        assert estimate.calls == len(content_fixtures["plan"].positions) + 1

    def test_the_estimate_is_positive_and_priced(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches an estimate that returns zero because it priced a model in
        FREE_MODELS, or multiplied by a price of None. A gate that always
        reports $0 lets everything through."""
        estimate = run(content_fixtures)

        assert estimate.input_tokens > 0
        assert estimate.worst_case_usd > 0


class TestTheArithmetic:
    def test_output_tokens_are_the_worst_case_for_every_call(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """A bound, not a guess: every call is assumed to fill
        MAX_OUTPUT_TOKENS. Catches an estimate that prices one call's output
        and multiplies nothing, which under-reports by the call count."""
        from lazyapply_core.compose.claude import MAX_OUTPUT_TOKENS

        estimate = run(content_fixtures)

        assert estimate.output_tokens == estimate.calls * MAX_OUTPUT_TOKENS

    def test_a_longer_plan_costs_more(self, content_fixtures: dict[str, Any]) -> None:
        """Catches an estimate that ignores the brief and returns a constant
        per call -- it would price a one-bullet position the same as a
        six-bullet one, and the whole point is to see the difference."""
        plan = content_fixtures["plan"]
        assert len(plan.positions) >= 2, "the fixture needs two positions"

        smaller = plan.model_copy(update={"positions": plan.positions[:1]})
        full = run(content_fixtures)
        trimmed = estimate_cv_cost(
            smaller,
            evidence=content_fixtures["by_id"],
            role=content_fixtures["role"],
            profile=content_fixtures["profile"],
            model="claude-haiku-4-5",
        )

        assert trimmed.worst_case_usd < full.worst_case_usd


class TestUnknownModels:
    def test_an_unpriced_model_raises(self, content_fixtures: dict[str, Any]) -> None:
        """Catches an estimate that treats an unknown model as free. The cost
        report already refuses to guess; a spend gate that silently prices a
        new model at $0 would wave through exactly the run worth stopping."""
        with pytest.raises(UnknownModelError):
            run(content_fixtures, model="claude-not-a-real-model")
```

- [ ] **Step 2: Run it and watch it fail**

```bash
cd core && uv run pytest tests/test_compose_estimate.py -v
```

Expected: `ModuleNotFoundError: No module named 'lazyapply_core.compose.estimate'`.

- [ ] **Step 3: Write `compose/estimate.py`**

```python
"""What a CV will cost, before any of it is spent.

The pipeline's call count is not a model's choice: it is
``len(plan.positions) + 1``, fixed by code before the first request. So the
spend question can be answered once, up front, and the run refused -- rather
than checked before every call the way an agent with a model-driven loop has
to.

Worst case, not a range. Every call is priced as though it filled
``MAX_OUTPUT_TOKENS``, because a gate wants a bound. A "typical" figure needs
an output-length multiplier nobody here has measured, and
``lazyapply cost`` already reports what was actually spent from the
provider's own token counts.

Input tokens come from ``embed.tokens.estimate_tokens`` -- chars over four,
documented there as "rough on purpose … answers cents or dollars before
spending". That is the right precision for this: the decision it informs is
whether to start, not what to bill.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from lazyapply_core.compose.brief import render_position, render_summary
from lazyapply_core.compose.claude import MAX_OUTPUT_TOKENS
from lazyapply_core.compose.prompts import POSITION_SYSTEM, SUMMARY_SYSTEM
from lazyapply_core.domain import Evidence, Profile, Role, SelectionPlan
from lazyapply_core.embed.tokens import estimate_tokens
from lazyapply_core.telemetry.pricing import cost_usd


@dataclass(frozen=True)
class CostEstimate:
    """The bound on one ``cv`` run."""

    calls: int
    input_tokens: int
    output_tokens: int
    """The worst case: every call filling its output ceiling."""

    worst_case_usd: float

    def summary(self) -> str:
        """One line, for the CLI."""
        plural = "s" if self.calls != 1 else ""
        return f"{self.calls} call{plural}, up to ${self.worst_case_usd:.4f}"


def estimate_cv_cost(
    plan: SelectionPlan,
    *,
    evidence: Mapping[str, Evidence],
    role: Role,
    profile: Profile,
    model: str,
) -> CostEstimate:
    """Price the calls ``compose_cv`` is about to make.

    The summary's brief is rendered from no bullets, because the bullets do
    not exist yet -- which understates that one call's input by the length of
    the lines it will be shown. It is one call out of ``n + 1`` and its own
    output ceiling dominates, so the bound holds.

    Raises:
        UnknownModelError: if ``model`` has no published price. Deliberate:
            a spend gate that prices an unrecognised model at zero would wave
            through exactly the run worth stopping.
    """
    briefs = [
        POSITION_SYSTEM + render_position(position, evidence=evidence, role=role)
        for position in plan.positions
    ]
    briefs.append(SUMMARY_SYSTEM + render_summary((), role=role, profile=profile))

    calls = len(briefs)
    input_tokens = estimate_tokens(briefs)
    output_tokens = calls * MAX_OUTPUT_TOKENS

    return CostEstimate(
        calls=calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        worst_case_usd=cost_usd(model, input_tokens=input_tokens, output_tokens=output_tokens),
    )
```

- [ ] **Step 4: Run the tests**

```bash
cd core && uv run pytest tests/test_compose_estimate.py -v
```

Expected: 5 passed. If `test_an_unpriced_model_raises` fails, check that `cost_usd` is reached — it raises through `price_for`, and a `model` in `FREE_MODELS` would return `0.0` before getting there.

---

### Task 6: Plan once, estimate, gate, seed

**Files:**
- Modify: `core/src/lazyapply_core/compose/pipeline.py`
- Modify: `core/src/lazyapply_core/compose/nodes.py:select`
- Modify: `core/src/lazyapply_core/cli/cv.py`
- Modify: `core/tests/test_cli_cv.py`

**Interfaces:**
- Consumes: `estimate_cv_cost` and `CostEstimate` from Task 5; `select` from Task 3's `nodes.py`.
- Produces: `compose_cv(..., max_spend: float | None = None)` raising `CompositionError` when the estimate exceeds it; `ComposeResult` gains `estimate: CostEstimate`; `select` returns `{}` when `state` already carries a `plan`.

The plan is built once. `compose_cv` builds and quotas it, estimates from it, gates, then seeds it into the graph's initial state — and `select` gains the same skip-what-is-already-there rule `compose` has had since slice 5.

- [ ] **Step 1: Write the failing test**

Append to `core/tests/test_cli_cv.py`, inside `TestComposeCommand`:

```python
    def test_max_spend_refuses_before_any_call(self, tmp_path: Path) -> None:
        """Catches a gate placed after the graph runs. The whole point is that
        the money is not spent: a check that happens once the bullets exist has
        already paid for them."""
        out = tmp_path / "cv.pdf"
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE_ROLES / "strong-match.txt"),
                "--fake",
                "--top-k",
                "5",
                "--data-dir",
                str(EXAMPLE_DATA),
                "--max-spend",
                "0.0000001",
                "--out",
                str(out),
            ],
        )

        assert result.exit_code == 1
        assert "would cost" in result.output
        assert not out.exists()

    def test_the_estimate_is_printed_on_a_normal_run(self, tmp_path: Path) -> None:
        """Catches an estimate computed and thrown away. Slice 8's claim is
        that the second run is free, and nothing can show that without the
        first run's number being visible."""
        out = tmp_path / "cv.pdf"
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE_ROLES / "strong-match.txt"),
                "--fake",
                "--top-k",
                "5",
                "--data-dir",
                str(EXAMPLE_DATA),
                "--out",
                str(out),
            ],
        )

        assert result.exit_code == 0
        assert "call" in result.output
        assert out.exists()
```

Add to `core/tests/test_compose_nodes.py`:

```python
class TestSelectSkipsASeededPlan:
    def test_a_plan_already_in_state_is_not_rebuilt(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """The pipeline builds the plan to estimate the cost, then seeds it.
        Catches a select that rebuilds unconditionally -- the graph would
        quietly compose against a different plan than the one that was
        priced, and the estimate would describe a run that never happened."""
        from lazyapply_core.compose.nodes import select

        plan = content_fixtures["plan"]
        trimmed = plan.model_copy(update={"positions": plan.positions[:1]})

        result = select(
            {
                "plan": trimmed,
                "report": content_fixtures["report"],
                "role": content_fixtures["role"],
                "profile": content_fixtures["profile"],
                "evidence": content_fixtures["by_id"],
            }
        )

        assert result == {}
```

`test_compose_nodes.py` needs `from typing import Any` and `import pytest` is not required; the fixture comes from `conftest.py`.

- [ ] **Step 2: Run them and watch them fail**

```bash
cd core && uv run pytest tests/test_cli_cv.py -k max_spend tests/test_compose_nodes.py -k Seeded -v
```

Expected: the CLI test fails with exit code 2 and `No such option: --max-spend`; the node test fails because `select` returns a rebuilt `{"plan": ...}` rather than `{}`.

- [ ] **Step 3: Make `select` skip a seeded plan**

In `nodes.py`, at the top of `select`:

```python
def select(state: ComposeState) -> ComposeState:
    """Decide what will be written, before anything is.

    Returns ``{}`` when the state already carries a plan. ``pipeline`` builds
    and quotas one in order to price the run, and rebuilding it here would
    compose against a different object than the one that was priced -- the
    same skip-what-is-already-there rule ``compose_node`` has for bullets.

    Two stages otherwise, deliberately separate. ``build_plan`` groups the
    matched requirements by employer and sources each heading's hard facts;
    ``apply_quota`` then cuts each position to what the page holds. The cut
    belongs here rather than inside ``build_plan`` so that grouping can be
    tested without a page budget quietly deciding the answer -- and it
    belongs *before* ``compose_node`` so the model is never paid to write a
    bullet the trim loop would discard.
    """
    if state.get("plan") is not None:
        return {}

    plan = build_plan(
        report=state["report"],
        role=state["role"],
        profile=state["profile"],
        evidence=tuple(state["evidence"].values()),
    )
    return {"plan": plan.model_copy(update={"positions": apply_quota(plan.positions)})}
```

- [ ] **Step 4: Plan, estimate and gate in `pipeline.py`**

Add to the imports:

```python
from lazyapply_core.compose.estimate import CostEstimate, estimate_cv_cost
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.compose.quota import apply_quota
```

Add `estimate: CostEstimate` to `ComposeResult`. Then in `compose_cv`, after the verdict gate and before `build_graph`:

```python
    plan = build_plan(
        report=report, role=role, profile=profile, evidence=tuple(evidence.values())
    )
    plan = plan.model_copy(update={"positions": apply_quota(plan.positions)})
    estimate = estimate_cv_cost(
        plan, evidence=evidence, role=role, profile=profile, model=composer.model_id
    )
    if max_spend is not None and estimate.worst_case_usd > max_spend:
        raise CompositionError(
            f"this CV would cost up to ${estimate.worst_case_usd:.4f} "
            f"({estimate.calls} calls), over the --max-spend of ${max_spend:.4f}"
        )

    final = build_graph(composer).invoke(
        {
            "report": report,
            "role": role,
            "profile": profile,
            "evidence": evidence,
            "plan": plan,
        }
    )
```

`composer.model_id` does not exist yet. Add it to the `Composer` protocol in `compose/base.py` as a read-only property, implement it on `ClaudeComposer` (returning `self._model`) and on `FakeComposer` (returning `"fake"`). `"fake"` is already in `pricing.FREE_MODELS`, so a `--fake` run estimates `$0.0000` and the gate never fires on it — which is correct, and is why the CLI test above uses `0.0000001` rather than `0`.

Return `estimate=estimate` from `ComposeResult`, and add `max_spend: float | None = None` to `compose_cv`'s signature.

- [ ] **Step 5: Wire the CLI**

In `cli/cv.py`, beside the other `Annotated` options:

```python
MaxSpend = Annotated[
    float | None,
    typer.Option("--max-spend", help="Refuse to start if the CV could cost more than this, in USD."),
]
```

Add `max_spend: MaxSpend = None` to both `cv` and `_compose`, pass it into `compose_cv`, and change `_compose` to return the estimate alongside what it already returns:

```python
    return result.rendered, result.trims, result.estimate
```

Print the estimate before the PDF line, and only for a real composition (the `--preview` path makes no calls):

```python
    if estimate is not None:
        typer.echo(estimate.summary())
```

- [ ] **Step 6: Run the tests**

```bash
cd core && uv run pytest tests/test_cli_cv.py tests/test_compose_nodes.py -v && uv run pytest -q
```

Expected: 750 passed (735 + 2 + 5 + 5 + 3). A failure in an existing `test_compose_repair.py` test means the seeded plan changed what the graph does — check that `select` returns `{}` and not `{"plan": state["plan"]}`, which LangGraph treats the same but which hides a rebuild.

- [ ] **Step 7: Prove the PDF is unchanged**

```bash
cd /Users/looply/Documents/code-projects/lazy-apply
(cd core && uv run lazyapply cv ../data/example/roles/strong-match.txt \
  --fake --in-memory --top-k 5 --data-dir ../data/example --out /tmp/after6.pdf)
cmp /tmp/before.pdf /tmp/after6.pdf && echo "IDENTICAL"
```

Expected: `IDENTICAL`, plus a new first line of output reading `7 calls, up to $0.0000`.

---

### Task 7: One retry when the schema comes back wrong

**Files:**
- Modify: `core/src/lazyapply_core/compose/prompts.py`
- Modify: `core/src/lazyapply_core/compose/claude.py:_call`
- Modify: `core/tests/test_compose_claude.py`

**Interfaces:**
- Consumes: `CompositionError` from `compose/base.py`.
- Produces: `RETRY_FEEDBACK: str` in `compose/prompts.py`; `ClaudeComposer._call` retrying once on a schema failure.

A `CompositionError` from the `isinstance` guard ends the CV after every earlier position has already been paid for. Bound 1, for the same reason as `REPAIR_LIMIT`: a model that could not satisfy the schema when told what was wrong will not satisfy it on the third ask. The retry is worth having only because the sunk cost is already paid.

- [ ] **Step 1: Write the failing test**

Add to `core/tests/test_compose_claude.py`:

```python
class TestTheSchemaRetry:
    def test_a_refusal_is_retried_once(self) -> None:
        """Catches a composer that gives up on the first bad response. A CV
        that dies on position four has already paid for one, two and three --
        the retry is cheap precisely because that money is gone either way."""

        class RefuseThenComply:
            def __init__(self) -> None:
                self.calls = 0
                self.messages = self

            def parse(self, **kwargs: Any) -> Any:
                self.calls += 1
                if self.calls == 1:
                    return _response(parsed=None)
                return _response(parsed=PositionBullets(bullets=[]))

        client = RefuseThenComply()
        composer = ClaudeComposer(client=client, model="claude-haiku-4-5")

        written = composer.write_position(
            POSITION, evidence=EVIDENCE, profile=PROFILE, role=ROLE
        )

        assert client.calls == 2
        assert written.bullets == []

    def test_the_second_failure_raises(self) -> None:
        """The bound. Catches a retry loop with no limit, which would spend a
        call per attempt against a model that is going to keep refusing."""

        class AlwaysRefuse:
            def __init__(self) -> None:
                self.calls = 0
                self.messages = self

            def parse(self, **kwargs: Any) -> Any:
                self.calls += 1
                return _response(parsed=None)

        client = AlwaysRefuse()
        composer = ClaudeComposer(client=client, model="claude-haiku-4-5")

        with pytest.raises(CompositionError, match="structured output"):
            composer.write_position(
                POSITION, evidence=EVIDENCE, profile=PROFILE, role=ROLE
            )

        assert client.calls == 2
```

`_response`, `POSITION`, `EVIDENCE`, `PROFILE` and `ROLE` are whatever the existing tests in that file already use — read the top of `test_compose_claude.py` and reuse its helpers rather than inventing new ones. If it has no `_response` helper, write one that returns an object with `parsed_output`, `usage` and `model` attributes shaped the way `record_anthropic` reads them.

- [ ] **Step 2: Run them and watch them fail**

```bash
cd core && uv run pytest tests/test_compose_claude.py -k SchemaRetry -v
```

Expected: both fail with `client.calls == 1`.

- [ ] **Step 3: Add the feedback text**

In `compose/prompts.py`:

```python
RETRY_FEEDBACK = """\

Your previous reply did not match the required structure. Send the same \
content again as a valid structured response, with every required field \
present. Change nothing else about what you wrote.\
"""
"""Appended to the prompt on the one schema retry.

"Change nothing else" because the failure is the envelope, not the prose. A
model told only that something was wrong tends to rewrite the content too,
and the content had already passed nothing -- it had not been looked at.
"""
```

- [ ] **Step 4: Retry once in `_call`**

```python
    def _call(self, *, system: str, prompt: str, output_format: type[T]) -> T:
        """One request, retried once if the schema comes back unsatisfied.

        Bounded at one for the same reason ``REPAIR_LIMIT`` is: a model that
        could not satisfy the schema when told what was wrong with its last
        attempt will not satisfy it on a third ask. The retry earns its place
        only because the sunk cost is already paid -- a CV that dies on the
        fourth position has already paid for the first three.

        A provider error is not retried here. The SDK already retries those
        ``max_retries`` times with backoff; doing it again at this level would
        multiply the two.
        """
        try:
            return self._attempt(system=system, prompt=prompt, output_format=output_format)
        except CompositionError:
            return self._attempt(
                system=system,
                prompt=prompt + RETRY_FEEDBACK,
                output_format=output_format,
            )
```

Rename the existing body to `_attempt` with the same signature, unchanged.

Note the one thing this gets wrong on purpose: a genuine provider failure now costs two attempts at this level on top of the SDK's own retries. Acceptable because `_build_client`'s error surfaces as a `CompositionError` only after the SDK has exhausted its retries, so the second attempt is a single extra request — and distinguishing the two error kinds would mean catching SDK exception types in a module whose whole point is that it does not leak them.

- [ ] **Step 5: Run the tests**

```bash
cd core && uv run pytest tests/test_compose_claude.py -v && uv run pytest -q
```

Expected: 752 passed — the running total across all five tasks is 735 + 2 (Task 3) + 5 (Task 4) + 5 (Task 5) + 3 (Task 6) + 2 (Task 7).

- [ ] **Step 6: Full checks**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
cd .. && wc -l core/src/lazyapply_core/compose/estimate.py \
                core/src/lazyapply_core/compose/claude.py \
                core/src/lazyapply_core/compose/pipeline.py
```

Expected: clean, and every file under 200 lines.

- [ ] **Step 7: REVIEW GATE — PR 5**

Stop. Walk the owner through:

1. `config.py`'s two new settings — and why the SDKs keep owning the backoff.
2. `estimate.py` — the `n + 1` call count, why it is worst-case only, and why an unpriced model raises rather than estimating zero.
3. `select`'s new skip, and why the plan must be the *same object* that was priced.
4. Run the CV command with `--max-spend 0.0000001` and read the refusal together.
5. Run it without the flag and show the estimate line above the PDF line.
6. The schema retry's bound, and the one thing it gets wrong on purpose (Step 4's note).

Then wait. After approval:

```bash
git add core/src/lazyapply_core/config.py \
        core/src/lazyapply_core/compose/claude.py \
        core/src/lazyapply_core/compose/estimate.py \
        core/src/lazyapply_core/compose/pipeline.py \
        core/src/lazyapply_core/compose/nodes.py \
        core/src/lazyapply_core/compose/prompts.py \
        core/src/lazyapply_core/compose/base.py \
        core/src/lazyapply_core/evaluate/claude.py \
        core/src/lazyapply_core/retrieve/claude.py \
        core/src/lazyapply_core/embed/voyage.py \
        core/src/lazyapply_core/cli/cv.py \
        core/tests/test_provider_clients.py \
        core/tests/test_compose_estimate.py \
        core/tests/test_compose_claude.py \
        core/tests/test_compose_nodes.py \
        core/tests/test_cli_cv.py
git status --short
```

Three commits, not one — they are three arguments:

```bash
git commit -m "feat(providers): retries and timeouts we chose, not inherited"
# then the estimate + gate files
git commit -m "feat(compose): what the CV will cost, before it costs it"
# then the retry files
git commit -m "feat(compose): one retry when the schema comes back wrong"
git push -u origin feat/spend-guard
gh pr create --base main --title "feat: spend guard, explicit retries, and one schema retry"
```

---

## Self-review

**Spec coverage.** Workstream A → Tasks 1–2. Workstream B → Task 4. Workstream C → Tasks 5–6. Workstream D → Task 3. Workstream E → Task 7. The spec's rejected item (prompt caching) has no task, correctly. Its two deferred items (retrieval-decisive judgment, the SKIP pre-gate) have no task, correctly — they belong to slice 9 with the evals.

**Placeholder scan.** No "TBD", no "add error handling", no "similar to Task N". Every code step carries the code. Two places name something to read rather than quote it: Task 7 Step 1 points at `test_compose_claude.py`'s existing helpers rather than inventing parallel ones, and Task 4 Step 6 uses `grep` to find the call sites rather than listing paths that may have moved. Both are deliberate — inventing a second `_response` helper or a stale path list would be the worse failure.

**Type consistency.** `CostEstimate` fields (`calls`, `input_tokens`, `output_tokens`, `worst_case_usd`, `summary()`) are used identically in Tasks 5 and 6. `estimate_cv_cost`'s signature matches between its definition (Task 5) and both call sites (Task 5 tests, Task 6 pipeline). `_build_client(api_key, *, max_retries, request_timeout_s)` is identical across all four modules and the test. `composer.model_id` is introduced in Task 6 Step 4 with its implementations named.

**One gap found and closed:** Task 6 needed `Composer.model_id`, which the spec never mentioned. Added to Task 6 Step 4 with the protocol change and both implementations, rather than left for the implementer to discover at the gate.
