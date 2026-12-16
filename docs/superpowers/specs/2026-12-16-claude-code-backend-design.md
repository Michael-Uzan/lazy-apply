# Claude Code backend — design

Date: 2026-12-16 · Size: small change · Step 1 of the local-first roadmap below

## Intent

Run every model call on the user's own Claude Code subscription (`claude -p`) instead of an
Anthropic API key. The owner wants to generate CVs daily without paying per token, and anyone who
clones the repo should be able to run it with the Claude Code they already have.

This is the first step of a direction change agreed in brainstorming: **local-first, TUI, no
hosted web app.** The roadmap, each step its own spec and gates:

1. Claude Code backend ← this doc
2. TUI (Textual): the CV, the revision moves, undo, open PDF, next posting (moved up from 4 at
   the Task 4 gate: it depends only on this step)
3. `~/LazyApply` home folder, `lazyapply init`, Qdrant local mode, `uv tool install` from GitHub
4. Inbox batch run: postings pasted into `inbox/` → fit each → CV where it fits → `out/<date>/`
5. Later: local embeddings (no Voyage key), onboarding (CV upload → evidence, interview-style)

`api/` (Phase 3) and `web/` (Phase 4) are dropped. CLAUDE.md is updated when this step lands.

## Goals

- `model_backend = "claude-code"` runs extraction, judgment and composition through `claude -p`,
  with output identical in shape to the API path.
- The existing CLI works unchanged on top of it: `fit`, `cv`, `revise`, `eval`.
- The suite stays offline: no test runs `claude`.

## Non-goals

- Embeddings. Voyage still needs its key (step 5).
- Speed. Measured ~3.7 s per call, sequential, as today.
- Any agentic use of Claude Code. It is a single structured call, no tools, no session.

## Anti-goals

- The user's Claude Code setup leaking into the pipeline: hooks, CLAUDE.md, memory, output
  styles changing CV prose. Measured: the owner's user settings add ~1,300 input tokens of
  injected context to a bare call.
- Private evidence written anywhere new: argv visible in `ps`, session transcripts in `~/.claude`.

## Approaches

- **A. Drop-in client (chosen).** `ClaudeCodeClient` mimics the one SDK call the three Claude
  modules make, `client.messages.parse(model, max_tokens, system, messages, output_format)`
  returning an object with `.parsed_output` and `.usage`. Injected through the existing
  `client=` seam. Retry, telemetry, refusal check and prompts stay exactly where they are.
- **B. Three new Protocol implementations.** Same behaviour, but `_call`'s retry, telemetry and
  refusal check copied three times — the duplication `_call` exists to remove.
- **C. Claude Agent SDK.** Same subprocess underneath, plus a dependency and an async API. No
  gain for single structured calls.

## Design

**Setting.** `model_backend: Literal["claude-code", "api"] = "claude-code"` in `config.py`.
Default is claude-code because the target user has Claude Code, not a key. `--fake` is unchanged
and wins over both.

**One client builder.** The three identical `_build_client` functions (`retrieve/`, `evaluate/`,
`compose/`) become one shared builder that returns the SDK client or `ClaudeCodeClient` by
setting. Removing the triplication is part of this change, not a side quest: otherwise the switch
lands three times.

**The call.** Prompt on **stdin**, never argv:

```
claude -p --model <id> --output-format json --json-schema <M.model_json_schema()>
          --system-prompt <system> --tools "" --setting-sources ""
          --no-session-persistence
```

run in a fresh temporary directory, so no project CLAUDE.md is discovered. `--bare` is not usable:
it refuses OAuth, which is the subscription.

**The response.** JSON with `is_error`, `structured_output`, `usage`, `total_cost_usd`.
`structured_output` is validated with `output_format.model_validate`; on success it becomes
`.parsed_output`, otherwise `.parsed_output` is `None` and the existing `_SchemaError` retry
path handles it unchanged.

**Errors.** `claude` not on PATH, not logged in, non-zero exit, timeout (`request_timeout_s`),
`is_error: true` → an exception the three modules already wrap into `ExtractionError` /
`EvaluationError` / `CompositionError`, with one readable line ("run `claude` and log in").
Transient failures retried up to `max_retries`, matching what the SDK does today.

**Telemetry.** Tokens from `usage`. Provider `claude-code`. The cost report labels it
subscription, list-price equivalent, not billed. `--max-spend` keeps gating on that equivalent:
it is the only measure of how much of the subscription a run uses. Never prompt or response text.

**Cache keys.** Unchanged. They fold the model id, not the backend, so answers cached through the
API are reused, and vice versa. The system prompt is replaced, not appended, so the model sees the
same instructions on both paths.

**Thinking off.** Added at the Task 4 gate. `claude -p` thinks by default and the CLI has no flag
for it, so every run gets `MAX_THINKING_TOKENS=0` in its environment. Measured on the sample
`cv` run: 265 s and 34,290 output tokens with thinking, 48 s and 3,877 without (cold cache).
It also restores parity with the SDK path, which never thinks.

**Tests.** `ClaudeCodeClient` takes an injected `runner` (argv, stdin → stdout, exit code). A fake
runner returns recorded JSON. Covered: argv carries no prompt text; isolation flags present;
schema passed; `structured_output` → parsed model; `is_error`, bad JSON, schema mismatch, timeout,
missing binary; usage → telemetry. One manual run against the real CLI at the gate.

## Left to the builder

Module and package name for the shared client, the exact retry classification of exit codes, and
how the cost report words "not billed".
