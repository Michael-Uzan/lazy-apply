# Claude Code Backend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run extraction, judgment and composition through `claude -p` on the user's Claude Code subscription, selected by one setting, with the API-key path kept as an opt-in.

**Architecture:** A `ClaudeCodeClient` mimics the one SDK call the three Claude modules make (`client.messages.parse(...)` → `.parsed_output`, `.usage`) by running `claude -p` through an injected runner. One shared `build_client(settings)` replaces the three duplicated `_build_client` functions and picks the backend. Telemetry gains a provider label so the cost report can say "subscription, not billed".

**Tech Stack:** Python 3.12, pydantic v2, `subprocess`, Claude Code CLI ≥ 2.1 (`--json-schema`, `--setting-sources`, `--no-session-persistence`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-16-claude-code-backend-design.md`

## Global Constraints

- `model_backend: Literal["claude-code", "api"] = "claude-code"`; `--fake` wins over both.
- Prompt text goes on **stdin**, never argv.
- argv always carries: `-p --model <id> --output-format json --json-schema <schema> --system-prompt <system> --tools "" --setting-sources "" --no-session-persistence`. Never `--bare` (refuses OAuth).
- Each call runs with `cwd` set to a fresh temporary directory.
- Timeout per call is `settings.request_timeout_s`; transient failures retried up to `settings.max_retries`.
- Cache keys unchanged: they fold the model id, never the backend.
- Telemetry records tokens only, never prompt or response text. Provider label `claude-code`.
- No test runs `claude` or makes a network call. Fakes, not mocks.
- House rules: `from __future__ import annotations`, module docstring carries the design argument, every test docstring names the wrong implementation it catches, module constants get a docstring.
- The owner sees every task before its commit. Stage files by name.

## Review Focus

1. **Not logged in / expired login** → one readable line naming `claude` and login, no retry. Test in Task 1 (`is_error` with a login message is not retried).
2. **`claude` not installed** → readable error, not a traceback. Test in Task 1 (runner raises `FileNotFoundError`).
3. **Model returns JSON that does not fit the schema** → `.parsed_output is None`, so the existing `_SchemaError` retry in `compose/claude.py` runs unchanged. Test in Task 1.
4. **Stdout that is not JSON** (a CLI warning, a crash) → readable error including the exit code, not a `JSONDecodeError` traceback. Test in Task 1.
5. **A configured model id the CLI rejects** (`claude-opus-5` is the extraction model) → `is_error` surfaces the CLI's own message. Covered by test 1's path; confirmed for real at the Task 4 gate.

---

### Task 1: `ClaudeCodeClient`

**Files:**
- Create: `core/src/lazyapply_core/llm/__init__.py` (empty for now, docstring only)
- Create: `core/src/lazyapply_core/llm/base.py` — `Runner` protocol, `RunResult`, `ClaudeCodeError`
- Create: `core/src/lazyapply_core/llm/claude_code.py` — `ClaudeCodeClient`, `subprocess_runner`
- Create: `core/tests/claude_code_fixtures.py` — `FakeRunner`
- Modify: `core/src/lazyapply_core/telemetry/providers.py` — add the `CLAUDE_CODE` constant only
- Test: `core/tests/test_claude_code_client.py`

**Interfaces:**
- Produces:
  - `RunResult` (frozen dataclass): `stdout: str`, `exit_code: int`
  - `Runner` (Protocol): `__call__(self, argv: Sequence[str], *, stdin: str, timeout_s: float) -> RunResult`. Raises `FileNotFoundError` when the binary is missing, `TimeoutError` on timeout.
  - `ClaudeCodeError(Exception)`
  - `subprocess_runner: Runner` — `subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout_s, cwd=<fresh TemporaryDirectory>)`; maps `subprocess.TimeoutExpired` → `TimeoutError`.
  - `ClaudeCodeClient(*, runner: Runner = subprocess_runner, max_retries: int, timeout_s: float, binary: str = "claude", sleep: Callable[[float], None] = time.sleep)` with attribute `messages` whose `parse(*, model: str, max_tokens: int, system: str, messages: list[dict[str, str]], output_format: type[T]) -> ClaudeCodeResponse`.
  - `ClaudeCodeResponse` (frozen dataclass): `parsed_output: BaseModel | None`, `usage: ClaudeCodeUsage`, `provider: str = CLAUDE_CODE`.
  - `ClaudeCodeUsage` (frozen dataclass): `input_tokens: int`, `output_tokens: int`.
  - `CLAUDE_CODE = "claude-code"` constant lives in `telemetry/providers.py` (beside `ANTHROPIC`, `VOYAGE`); import it from there.
- `max_tokens` is accepted and ignored (the CLI has no flag for it); say so in the docstring.
- `messages` must hold exactly one user message; its `content` is the stdin.

- [ ] **Step 1: Write `FakeRunner` and the failing tests**

`FakeRunner` records `(argv, stdin, timeout_s)` per call and returns queued outcomes, each a `RunResult` or an exception to raise. Helper `ok(structured: dict, input_tokens=10, output_tokens=5) -> RunResult` builds stdout shaped like the real CLI: `{"type":"result","is_error":false,"structured_output":…,"usage":{"input_tokens":…,"output_tokens":…}}`; `failed(message: str, status: int | None) -> RunResult` builds `is_error: true, "result": message, "api_error_status": status` with exit code 1.

Tests (schema `ExtractedRole` from `retrieve/schema.py`, a valid instance as `RESULT` as in `test_claude_extractor.py`):

```python
class TestArgv:
    def test_prompt_is_on_stdin_not_argv(self): ...
        # stdin == "SECRET evidence"; "SECRET" not in any argv element
    def test_isolation_flags_are_always_passed(self): ...
        # argv contains "-p", "--tools" followed by "", "--setting-sources" followed by "",
        # "--no-session-persistence", "--output-format" followed by "json"; "--bare" absent
    def test_system_prompt_replaces_claude_codes_own(self): ...
        # "--system-prompt" followed by the system text; "--append-system-prompt" absent
    def test_schema_and_model_are_passed(self): ...
        # json.loads(value after "--json-schema") == ExtractedRole.model_json_schema()
        # value after "--model" == "claude-haiku-4-5"
    def test_timeout_is_passed_to_the_runner(self): ...

class TestResponse:
    def test_structured_output_becomes_a_validated_model(self): ...
        # isinstance(resp.parsed_output, ExtractedRole) and == RESULT
    def test_usage_is_read_from_the_cli(self): ...
        # resp.usage.input_tokens == 10, output_tokens == 5, resp.provider == "claude-code"
    def test_output_that_misses_the_schema_is_none_not_an_error(self): ...
        # ok({"title": "x"}) -> parsed_output is None, no raise (Review Focus 3)

class TestFailure:
    def test_missing_binary_says_to_install_claude_code(self): ...
        # runner raises FileNotFoundError -> ClaudeCodeError, message contains "claude" and "install"
    def test_error_result_is_raised_with_the_clis_message(self): ...
        # failed("Invalid API key · Please run /login", None) -> ClaudeCodeError containing that text,
        # runner called once (Review Focus 1, 5)
    def test_stdout_that_is_not_json_names_the_exit_code(self): ...
        # RunResult("Segmentation fault", 139) -> ClaudeCodeError containing "139" (Review Focus 4)
    def test_transient_failures_are_retried_up_to_max_retries(self): ...
        # max_retries=2, outcomes [failed(.., 529), TimeoutError(), ok(..)] -> succeeds, 3 calls,
        # sleep called twice
    def test_retries_stop_at_max_retries(self): ...
        # max_retries=1, two failed(.., 500) -> ClaudeCodeError, 2 calls
```

Each test gets the house-style docstring naming the wrong implementation it catches (e.g. the stdin test: "Catches a client that passes the prompt as a positional argument, where it is visible to every user on the machine through `ps` — and the prompt carries the evidence.").

- [ ] **Step 2: Run to watch them fail**

Run: `uv run pytest tests/test_claude_code_client.py -v`
Expected: collection error, `ModuleNotFoundError: lazyapply_core.llm`.

- [ ] **Step 3: Implement `llm/base.py` and `llm/claude_code.py`**

Transient means: `TimeoutError`, or `is_error` with `api_error_status` 429 or ≥ 500. Everything else fails at once. Backoff `sleep(RETRY_BACKOFF_S * attempt)` with `RETRY_BACKOFF_S = 2.0` as a documented module constant. Schema validation uses `output_format.model_validate(structured)` inside `try/except ValidationError` → `None`.

The module docstring carries the argument from the spec: why a drop-in client and not three classes, why stdin, why each isolation flag (the measured 1,300 injected tokens), why not `--bare`.

- [ ] **Step 4: Run to watch them pass**

Run: `uv run pytest tests/test_claude_code_client.py -v` → all PASS.

- [ ] **Step 5: Gate. Show the owner, then commit**

```bash
git add core/src/lazyapply_core/llm/__init__.py core/src/lazyapply_core/llm/base.py \
  core/src/lazyapply_core/llm/claude_code.py core/tests/claude_code_fixtures.py \
  core/tests/test_claude_code_client.py core/src/lazyapply_core/telemetry/providers.py
git commit -m "feat: add a Claude Code client that speaks the SDK's parse call"
```

---

### Task 2: One client builder, chosen by `model_backend`

**Files:**
- Modify: `core/src/lazyapply_core/config.py` — add `model_backend`
- Modify: `core/src/lazyapply_core/llm/__init__.py` — `build_client`
- Modify: `core/src/lazyapply_core/retrieve/claude.py`, `evaluate/claude.py`, `compose/claude.py` — delete `_build_client`, make `client` required, drop `api_key` / `max_retries` / `request_timeout_s` from the constructors
- Modify: `core/src/lazyapply_core/retrieve/__init__.py`, `evaluate/__init__.py`, `compose/__init__.py` — pass `client=build_client(settings)`
- Test: `core/tests/test_llm_build_client.py`

**Interfaces:**
- Consumes: `ClaudeCodeClient` (Task 1).
- Produces: `build_client(settings: Settings) -> Any` in `lazyapply_core.llm`. Returns a `ClaudeCodeClient(max_retries=settings.max_retries, timeout_s=settings.request_timeout_s)` for `"claude-code"`; for `"api"` returns `anthropic.Anthropic(api_key=…, max_retries=…, timeout=…)`, raising `ValueError("ANTHROPIC_API_KEY is not set; add it to .env, or set MODEL_BACKEND=claude-code")` when the key is empty. `ValueError` is already in `service.USER_ERRORS`, so it prints as one line. `anthropic` imported locally, as today.

- [ ] **Step 1: Write the failing tests**

```python
def test_claude_code_is_the_default_backend(): ...
    # Settings(_env_file=None).model_backend == "claude-code"
def test_claude_code_backend_needs_no_api_key(): ...
    # isinstance(build_client(Settings(_env_file=None, anthropic_api_key="")), ClaudeCodeClient)
def test_api_backend_without_a_key_names_both_ways_out(): ...
    # pytest.raises(ValueError, match="ANTHROPIC_API_KEY") and match "claude-code"
def test_api_backend_builds_the_sdk_client(): ...
    # model_backend="api", anthropic_api_key="sk-test" -> isinstance(anthropic.Anthropic)
def test_retries_and_timeout_reach_the_claude_code_client(): ...
```

Check how existing tests construct `Settings` without the developer's `.env` and follow that.

- [ ] **Step 2: Run to watch them fail** — `uv run pytest tests/test_llm_build_client.py -v`, expected `ImportError: cannot import name 'build_client'`.

- [ ] **Step 3: Implement.** Add the setting with a docstring stating why `claude-code` is the default. Write `build_client`. Delete the three `_build_client`s and the now-unused constructor parameters. Update each `ClaudeX` docstring's `client` arg ("the SDK client or a `ClaudeCodeClient`"). Run `grep -rn "api_key=" src tests` and fix every caller.

- [ ] **Step 4: Full suite** — `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`, all green.

- [ ] **Step 5: Gate. Show the owner, then commit**

```bash
git add core/src/lazyapply_core/config.py core/src/lazyapply_core/llm/__init__.py \
  core/src/lazyapply_core/retrieve/claude.py core/src/lazyapply_core/retrieve/__init__.py \
  core/src/lazyapply_core/evaluate/claude.py core/src/lazyapply_core/evaluate/__init__.py \
  core/src/lazyapply_core/compose/claude.py core/src/lazyapply_core/compose/__init__.py \
  core/tests/test_llm_build_client.py   # plus any test file the grep touched, by name
git commit -m "feat: choose the model backend in one place, Claude Code by default"
```

---

### Task 3: Telemetry says who paid

**Files:**
- Modify: `core/src/lazyapply_core/telemetry/providers.py` — `record_anthropic` reads `getattr(response, "provider", ANTHROPIC)`
- Modify: `core/src/lazyapply_core/telemetry/report.py` — `Summary.subscription_usd: float`
- Modify: `core/src/lazyapply_core/cli/cost.py` — one extra line when `subscription_usd > 0`
- Test: `core/tests/test_telemetry_wiring.py`, `core/tests/test_cost_report.py`, `core/tests/test_cli_cost.py` (extend)

**Interfaces:**
- Consumes: `ClaudeCodeResponse.provider` (Task 1), `CLAUDE_CODE`.
- Produces: `Summary.subscription_usd` = sum of `cost_usd` over non-cached events with `provider == CLAUDE_CODE`. `total_usd` is unchanged, so `--max-spend` keeps gating on the list-price equivalent, as the spec decides.

- [ ] **Step 1: Failing tests**

```python
def test_a_claude_code_response_is_recorded_under_its_own_provider(): ...
    # ClaudeExtractor(client=ClaudeCodeClient(runner=FakeRunner([ok(...)]), ...), telemetry=log)
    # -> log.events[0].provider == "claude-code"
def test_sdk_responses_still_record_anthropic(): ...
def test_subscription_spend_is_summed_apart_from_billed_spend(): ...
    # one anthropic + one claude-code event -> subscription_usd == cost of the claude-code one,
    # total_usd == both
def test_cost_command_says_subscription_calls_are_not_billed(): ...
    # output contains "subscription" and "not billed"
```

- [ ] **Step 2: Run to watch them fail** — the provider test fails with `'anthropic' != 'claude-code'`.

- [ ] **Step 3: Implement.** The cost line reads: `$X.XXXX of that on your Claude Code subscription (list-price equivalent, not billed)`.

- [ ] **Step 4: Full suite green** (same command as Task 2).

- [ ] **Step 5: Gate. Show the owner, then commit**

```bash
git add core/src/lazyapply_core/telemetry/providers.py core/src/lazyapply_core/telemetry/report.py \
  core/src/lazyapply_core/cli/cost.py core/tests/test_telemetry_wiring.py \
  core/tests/test_cost_report.py core/tests/test_cli_cost.py
git commit -m "feat: report Claude Code calls as subscription use, not billed spend"
```

---

### Task 4: Real run, docs, PR

**Files:**
- Modify: `CLAUDE.md` — Stack line (Claude via Claude Code by default, API opt-in); replace the `api/` Phase 3 and `web/` Phase 4 sections with the local-first roadmap from the spec; add `llm/` to Structure
- Modify: `README.md` — setup: Claude Code logged in replaces `ANTHROPIC_API_KEY`; `MODEL_BACKEND=api` as the alternative. Stay under 230 lines.
- Modify: `.env.example` — add `MODEL_BACKEND=claude-code` with a comment. **The owner edits this file**: auto mode blocks reading it, so show the line and ask the owner to add it.

- [ ] **Step 1: Real call, the owner's subscription, sample data**

```bash
uv run lazyapply fit ../data/example/roles/strong-match.txt --in-memory --data-dir ../data/example
uv run lazyapply cv ../data/example/roles/strong-match.txt --in-memory --top-k 5 \
  --data-dir ../data/example --out /tmp/check.pdf
uv run lazyapply cost --data-dir ../data/example
```

Expected: a verdict with citations; a one-page PDF (open it); the cost report shows the subscription line. If `claude-opus-5` is rejected by the CLI (Review Focus 5), stop and raise it at the gate. Do not change the model id on your own. Record the wall time of the `cv` run for the PR.

- [ ] **Step 2: Clear the cache for the role and run `fit` again**, to confirm the cache hit did not hide the real path. Use `--cache-dir` pointed at a scratch folder.

- [ ] **Step 3: Docs.** Make the edits above. Check `.claude/rules/` for anything this made wrong; `data-privacy.md` says "Secrets live in `.env`", which still holds.

- [ ] **Step 4: Gate. Show the run output, the PDF and the doc diff. Wait for approval.**

- [ ] **Step 5: Commit, push, PR**

```bash
git add CLAUDE.md README.md docs/superpowers/specs/2026-12-16-claude-code-backend-design.md \
  docs/superpowers/plans/2026-12-16-claude-code-backend.md
git commit -m "docs: Claude Code is the default backend; drop the API and web phases"
git push -u origin feat/claude-code-backend
gh pr create --base main --title "feat: run the pipeline on Claude Code instead of an API key" --body "…"
```

Body: 1–3 bullets, a `README:` line, a `.claude:` line, a `Verified:` line naming the checks and the real run with its wall time. No new dependency. Never merge.
