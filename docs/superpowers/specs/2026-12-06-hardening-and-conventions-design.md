# Hardening and conventions — design

**Status:** proposed
**Date:** 2026-12-06
**Scope:** an insert between Phase 2 slice 7 and slice 8. Not a phase of its own.
**Relates to:** `docs/phase-2-design.md`, `docs/superpowers/plans/2026-11-23-cv-composer-model-and-cache.md`

## Why now

Slice 7 finished the verification layer, so the composer is correct before it is
cheap. Slice 8 makes it cheap — a bullet cache, a CV store, reuse end to end.
Four things are easier to fix underneath that work than through it:

- `compose/graph.py` is 315 lines and slice 8 adds cache nodes to the same file.
- Slice 8's claim is "the second run is free", and nothing in the system can
  currently say what the first run cost *before* paying for it.
- Every provider client is built with the SDK's default retry behaviour, which
  we neither chose nor record.
- The repo has no committed rules. Every convention this project follows lives
  in a chat transcript or in one reviewer's head.

The last of those is the reason this document exists before the code.

## What this is not

No new user-facing capability. No change to any verdict, any prompt's wording,
any rendered CV, or any cache key. A CV composed before this insert and after it
must be byte-identical. That is the acceptance condition for workstreams B–E.

## Audit: where we actually stand

Measured against `../hlid` (the Lenovo assignment: an LLM security-review CLI)
and `../portfolio`, which already carry some of what is missing here.

| Concern | lazy-apply today | Verdict |
|---|---|---|
| Prompt text location | Three modules, 278 lines: `retrieve/prompts.py`, `evaluate/prompts.py`, `compose/prompts.py`, with layout split into `compose/brief.py`. A grep for prompt text outside them returns nothing | **Adequate.** Colocated by stage rather than centralised in one folder, which suits a three-stage pipeline: the prompt sits beside the schema and the client it feeds |
| Structured-output validation | pydantic via `messages.parse(output_format=…)`, then an `isinstance` guard, then `evaluate/verifier.py` for grounding and `compose/verify/{content,prose,facts,layout}.py` for truth | **Stronger than hlid.** hlid validates shape; this validates shape *and* whether the claim is supported |
| Deterministic control flow | A fixed LangGraph DAG. The model is called at exactly three seams (extract, judge, compose) and never chooses what happens next. Two cycles, both owned by code and bounded: `TRIM_LIMIT`, `REPAIR_LIMIT = 1`. The verdict is pure arithmetic | **Stronger than hlid**, whose loop is model-driven |
| Prompt-change cache invalidation | `compose/keys.py:PROMPT_VERSION`, folded into `position_key` and `plan_key` | **Already handled** |
| Role-extraction cache key | `content_hash` normalises whitespace before hashing, so a reflowed posting does not repay Opus | **Already handled** |
| Spend control | Cost is recorded *after* each call (`usage.jsonl`, `lazyapply cost`). Nothing can refuse to start a run | **Gap — workstream C** |
| Retries | None written. The Anthropic SDK's default `max_retries=2` applies by accident: not configured, not bounded by a deadline, not recorded. `telemetry/report.py:9` already notes a rate-limited retry skewing median latency, which means this has bitten us with no trace | **Gap — workstream B** |
| Parse-failure recovery | A `CompositionError` ends the CV after every other position has already been paid for | **Gap — workstream E** |
| Committed conventions | None. No `CLAUDE.md`, no `.claude/` | **Gap — workstream A** |

### What we deliberately do not copy from hlid

hlid has `maxSteps`, a wrap-up prompt, `consecutiveInvalidTurns`, and a
`while (true)` orchestrator with a `checkLimits` gate before every call. All of
it exists because hlid's model picks its own next tool and must be fenced in.

This pipeline's graph makes those states unreachable: the number of model calls
in a `cv` run is `n_positions + 1 + repairs`, every term fixed by code before the
first call. Porting hlid's guards would add configuration nothing can trigger,
and would read — to anyone reviewing this repo beside that one — as having copied
a pattern without understanding why it was needed. The structural bound is the
better answer, and workstream C is what makes it visible.

### Prompt caching: measured, and rejected

An earlier draft of this work proposed `cache_control` on the system prompts, on
the reasoning that `compose/claude.py` re-sends `POSITION_SYSTEM` on each of its
`n + 1` calls per CV. Measured, the system prompts are:

| Prompt | chars | ~tokens |
|---|---|---|
| `compose.POSITION_SYSTEM` | 1729 | 432 |
| `evaluate.MATCHING_SYSTEM` | 2051 | 512 |
| `retrieve.EXTRACTION_SYSTEM` | 1816 | 454 |
| `compose.SUMMARY_SYSTEM` | 923 | 230 |

Anthropic's minimum cacheable prefix is 2048 tokens on Haiku models, and both
`composition_model` and `judgment_model` are `claude-haiku-4-5`. A
`cache_control` block on any of these would be accepted by the API and silently
ignored.

Caching could only pay by making a longer shared prefix — system plus the role
block plus whatever evidence repeats across the per-position calls — clear 2048
tokens. That restructures the brief to chase a discount on input tokens that
already cost fractions of a cent, when slice 8's bullet cache removes the call
entirely. **Dropped, not deferred.** This section exists so the idea is not
re-proposed without the measurement.

## Workstream A — `.claude/` and `CLAUDE.md`

The largest change, and the one that should land first, because it governs how
workstreams B–E and tasks 26–30 get built. Written after the fact it would
document nothing that steered the work.

Ported from `../portfolio`, whose structure is already proven, and adapted from
TypeScript/React to Python. Keeping the two repos' conventions recognisably the
same is itself worth something: they are both portfolio pieces, read together.

```
CLAUDE.md                      what this project is, stack, structure, commands
.claude/
  rules/
    workflow.md                branches, PRs, gates, the approval rule
    code-style.md              Python style, comments, file size
    naming-structure.md        module layout, where a constant lives
    testing.md                 what gets a test, and what its docstring must say
    data-privacy.md            the real-data rule, stated once and prominently
  settings.json                permissions + hooks
```

### `CLAUDE.md`

Mirrors portfolio's: what the project is in a paragraph, the stack, the `core/`
tree with one line per package, the commands (`uv run pytest`, `uv run ruff
check .`, `uv run mypy`, the `lazyapply` subcommands), and a link list to the
rules. Deliberately short — it is the file that is always in context, so
everything that can live in a linked rule does.

It also carries the two forward-looking sections the user asked for, present but
near-empty until their phase arrives:

- `api/` — Phase 3. FastAPI conventions go here.
- `web/` — Phase 4. The `src/consts/` + `src/types/` convention and most of
  portfolio's `react-ui.md` port across nearly unchanged.

### `.claude/rules/workflow.md`

The rule the user stated, written down. Ported from portfolio's version, which
already says it:

- **Never commit or push to `main`.** Every change on a branch.
- Branch names: `feat/<topic>`, `fix/<topic>`, `chore/<topic>`,
  `refactor/<topic>`, `docs/<topic>`. kebab-case, short.
- Non-trivial work gets a spec in `docs/superpowers/specs/` and a plan in
  `docs/superpowers/plans/`.
- TDD on pure logic: the failing test first.
- Before asking to commit: `uv run pytest && uv run ruff check . && uv run ruff
  format --check . && uv run mypy`.
- **Show the result first and wait for approval.** Never commit or push before
  the user has seen it. Iterate locally so there are no "add X, revert X" pairs
  in history.
- Stage explicitly, file by file. Never `git add -A` — the user edits config in
  parallel.
- After approval: commit (Conventional Commits), push, open the PR with `gh`.
- **Never merge.** The user merges.
- Review gates: stop at each one, explain the code, prove it, wait for the word.

### `.claude/rules/code-style.md`

What this codebase already does, made explicit so it survives a contributor who
has not read 30 commits:

- Source files ≤ ~200 lines. Split by responsibility before they sprawl.
- Comments are sparse and short, and explain a non-obvious *why*. No comment
  that restates the code.
- Module docstrings carry the design argument — why this module exists and what
  the alternative was. This is the house style and the most distinctive thing
  about the codebase; a reviewer reads it first.
- Blank line before `return` unless it opens the block. No logic inline in a
  `return`.
- Meaningful names. No single-letter identifiers outside `i`/`j`, `x`/`y`.
- `from __future__ import annotations` at the top of every module.
- pydantic models are frozen; update with `model_copy(update=…)`.
- Prompt text lives only in a `prompts.py`. Prompt *layout* lives beside it in
  its own module, because layout is the half worth unit-testing.
- Tuned numbers live in `config.py` or a module-level constant with a docstring,
  never inside a prompt string: a number in a prompt cannot be unit-tested,
  swept against the golden set, or explained to a user.

### `.claude/rules/naming-structure.md`

- `domain/` imports nothing from siblings and touches no network.
- Each external service is a protocol in `base.py` with a real implementation
  and a fake, so the suite runs offline with no key.
- Verification modules are split by *what they read*, not by severity.
- Where a constant lives: `config.py` for anything a user might tune,
  module-level beside its only consumer otherwise.

### `.claude/rules/testing.md`

- Pure logic is TDD'd. Watch it fail first.
- **Every test docstring names the wrong implementation it would catch.** This
  is already universal in `core/tests/` and is the single rule most worth
  writing down.
- Tests import cross-file fixtures by bare module name; there is no
  `tests/__init__.py`.
- Fakes, never mocks, for `Embedder`, `VectorStore`, `Evaluator`, `Composer`.
- No test may make a network call.

### `.claude/rules/data-privacy.md`

Short, and first in the list for a reason.

- `data/` is gitignored. Only `data/example/` is committed.
- `data/michael/` holds real contact details and employment history. It must
  never be committed, pasted into a prompt shown in a doc, or sent anywhere that
  is not the model call that needs it.
- Secrets live in `.env`, never in `config.py` defaults, never in telemetry.
- `usage.jsonl` records token counts and costs, never prompt or response text.

### `.claude/settings.json`

Permissions for the commands that should never need a prompt — `uv run pytest`,
`uv run ruff …`, `uv run mypy`, `git status`, `git diff` — plus two hooks:

1. **`PreToolUse` on Bash:** refuse `git commit`, `git push` and `git merge`
   when `HEAD` is `main`, and refuse `git add -A` / `git add .`. Makes the
   workflow rule mechanical instead of remembered. Portfolio enforces its
   lint rule the same way, with a `PostToolUse` hook.
2. **`PostToolUse` on Edit/Write:** run `uv run ruff format` on the touched
   `.py` file. Portfolio's equivalent runs `eslint --fix`; this removes the
   "ruff reformatted 1 file" round-trip that has cost a step several times.

Both hooks need `jq`, as portfolio's does.

## Workstream B — provider discipline

`max_retries` and `timeout` passed explicitly at all four client construction
sites: `compose/claude.py`, `evaluate/claude.py`, `retrieve/claude.py` and
`embed/voyage.py`, each currently calling the SDK constructor with an API key and
nothing else.

Values in `config.py` beside the model ids:

```python
max_retries: int = 5
"""Passed to every provider client. The SDK's own default is 2, which is a
choice this project should be making rather than inheriting."""

request_timeout_s: float = 60.0
```

The attempt count goes into the telemetry record, so a slow run and a
rate-limited run stop looking the same in `lazyapply cost`. This is the one place
hlid is straightforwardly ahead: its `callLlmWithRetry` records every attempt,
respects `Retry-After`, and never sleeps past the run deadline.

We take the recording and the explicit bound. We do not take the hand-written
backoff loop: the Anthropic and Voyage SDKs both implement exponential backoff
with jitter already, and replacing that with our own would be more code doing
the same job slightly worse.

## Workstream C — spend discipline

A pure function, in a new `compose/estimate.py`:

```python
def estimate_cv_cost(plan: SelectionPlan, *, evidence, role, profile, model: str) -> CostEstimate
```

It renders each position's brief with the existing `compose/brief.py`, estimates
input tokens with the existing `embed/tokens.py:estimate_tokens` (chars ÷ 4,
already documented as "rough on purpose … answers cents or dollars before
spending"), assumes `MAX_OUTPUT_TOKENS` per call as the worst case, and prices
the result through `telemetry/pricing.py`, which already raises on an unknown
model rather than costing nothing.

Surfaced two ways:

- Printed before the first call: `7 calls, up to $0.006`.
- `--max-spend` on `cv`: if the worst case exceeds it, refuse to start and print
  the estimate. Default `None`, so behaviour is unchanged unless asked for.

Worst case only — one number, not a range. A "typical" figure needs an
output-length multiplier nobody has measured, and a gate wants the bound rather
than the guess. `lazyapply cost` already reports what was actually spent, from
the provider's own token counts.

The plan is built once, not twice. `compose_cv` builds and quotas the plan,
estimates from it, then seeds it into the graph's initial state; `select` gains
the same skip-what-is-already-there rule `compose` has had since slice 5.

This is hlid's `checkLimits` idea reduced to what a deterministic pipeline
actually needs. hlid must re-check before every call because it cannot know how
many calls there will be. We can know, so we check once, before spending
anything — which is strictly more useful: the run is refused rather than
abandoned halfway with a partial CV and a real bill.

Unit-testable with zero API calls, like `verdict.py`.

## Workstream D — `compose/graph.py` split

315 lines, the largest file in the repo, against a ~200-line target — and slice 8
adds cache nodes to it.

| File | Holds |
|---|---|
| `compose/graph.py` | `ComposeState`, `REPAIR_LIMIT`, `build_graph`, `after_verify` |
| `compose/nodes.py` | the node functions: `select`, `compose_node`, `summarize_node`, `assemble`, `render`, `verify`, `repair`, `recheck_coverage`, `_bullets_of` |

The wiring is what a reader opens first and the only thing that answers "what is
the shape of this pipeline"; today it is buried under 200 lines of node bodies.
`after_verify` stays with the wiring because it *is* wiring — it names edges.

No behaviour change, no test changes beyond imports.

## Workstream E — one parse-failure retry

On a `CompositionError` raised by the `isinstance` guard in
`compose/claude.py:_call` — a refusal, or a stop before the schema was satisfied
— retry once, appending the failure to the prompt, in the shape of hlid's
`prompts/validationFeedback.ts`.

Bound 1, for the same reason as `REPAIR_LIMIT`: a model that could not satisfy
the schema when told exactly what was wrong with its last attempt will not
satisfy it on the third ask. The retry is worth having only because the sunk
cost is already paid — a CV that dies on position four has already paid for
positions one to three.

Lowest priority of the five. Can slip to slice 9 without blocking anything.

## Deferred, with a reason

**Retrieval-decisive judgment** — skipping the Haiku call when the top retrieval
score is decisively high or low. The saving is real (a clearly-bad posting would
cost nothing at all), but Phase 1 measured a correct match at 0.353 against a
nonsensical one at 0.333 — 0.020 apart — so there may be no decisive band to
find. This is a question for the golden set, not for a design document. It
belongs in slice 9 beside the CV evals, as a measured experiment with recall
numbers attached.

**A SKIP pre-gate from retrieval alone** — computing the best coverage retrieval
could possibly support and returning SKIP below `skip_below` without any model
call. Pure code and provably safe, since it is an upper-bound argument. Same
slice, same reason: it needs the eval harness to show it never changes a verdict.

## Git and PR workflow

Adopted from `../portfolio/.claude/rules/workflow.md`, unchanged in substance.
One branch and one PR per topic, merged by the user at its review gate.

```
git switch -c <type>/<topic>
# work, gate, approval
git add <explicit paths>
git commit
git push -u origin <type>/<topic>
gh pr create --base main --title "<type>: <summary>" --body "<body>"
```

PR body: one to three bullets on what changed, a `.claude:` line saying what
changed there or "no changes needed", and one `Verified:` line naming the checks
that ran.

### Sequencing

| PR | Branch | Contents |
|---|---|---|
| 1 | `feat/verification-layer` | The four slice-7 commits already written (`11d4561`…`4a4f863`) |
| 2 | `docs/phase-2-hardening` | This spec, plus its implementation plan |
| 3 | `chore/claude-rules` | Workstream A |
| 4 | `refactor/compose-graph-split` | Workstream D |
| 5 | `feat/spend-guard` | Workstreams B and C |
| 6 | `feat/bullet-cache` … | Slice 8 onward, as the existing plan has it |

Workstream E joins PR 5 if it is quick, slice 9 otherwise.

### One open decision

The four slice-7 commits are on local `main`, unpushed, made before the
never-commit-on-main rule existed. Two ways to reconcile:

- **Move them.** Create `feat/verification-layer` at `4a4f863`, then reset local
  `main` to `origin/main`. The commits survive on the branch; nothing is lost;
  `main` ends up matching the rule exactly, and slice 7 gets the PR review it
  has not had. Needs explicit confirmation before the reset runs.
- **Grandfather them.** Push `main` once as-is and apply the rule from PR 2
  onward. Zero risk, one stretch of history that does not match the rule.

Recommendation: move them. Slice 7 is 400 lines of verification logic that has
only ever been reviewed as prose in a chat window, and a PR is the right surface
for it.

## Verification

Per workstream:

- **A** — the hooks fire: a `git commit` attempted on `main` is refused; editing
  a `.py` file leaves it already `ruff format`-clean. Every rule file states
  something true of the code today, checked by reading it against the tree.
- **B** — a test asserts each client is constructed with the configured
  `max_retries` and `timeout`, using the injected-client seam the composer
  already has. Offline, no key.
- **C** — unit tests on `estimate_cv_cost` for call count and worst-case
  arithmetic; a CLI test that `--max-spend 0.0001` refuses to start and prints
  the estimate; `UnknownModelError` still raises rather than estimating zero.
- **D** — the existing suite passes with no changes beyond imports.
- **E** — a fake composer returning the wrong schema once, then a valid one,
  produces a CV; returning it twice fails with the bound reported.

Across all five: `uv run pytest`, `uv run ruff check .`, `uv run ruff format
--check .`, `uv run mypy` clean, and `lazyapply cv data/example/roles/strong-match.txt
--fake` produces a byte-identical PDF to the one it produces today.

## Out of scope

Prompt caching (measured above and rejected). Any change to prompt wording, cache
keys, verdict thresholds or the rendered template. CI — the repo has none, and
adding it is a Phase 3 concern once there is an API to test. Scaffolding `api/`
or `web/` before their phase.
