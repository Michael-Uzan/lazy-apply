# Profile screen, slice 2 (evidence tab, no AI) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Write, change and delete every story from the evidence tab with guided template fields and no
AI; keep evidence front matter in step with positions; and hand a save to the running TUI from the
next posting on.

**Architecture:** The `.md` files stay the only copy. `ingest/parser.py` is split first, then learns
to skip a `<!-- your words … -->` block (`ingest/words.py` owns its encoding both ways). A new
`stories/` package reads and writes story files (splicing one story, leaving the rest byte for byte,
refusing a stale write by fingerprint, validating through the real parser before writing), loads the
built-in templates and rewrites front matter when a position changes. `tui/profile/evidence_tab.py`
only shows and collects. A save posts a reload to the app, which builds a new `Session` on a
background thread and hands it over the way `retuned` does.

**Tech Stack:** Python 3.12, PyYAML, pydantic v2, Textual, pytest (pilot via `tui_fixtures.drive`).

**Spec:** `docs/superpowers/specs/2026-12-27-profile-screen-design.md` (slice 2; "Storage — approach
A", "Positions and evidence stay in step", "Changes reach the running TUI"). Look: mockup v4 §2 and §4,
`.superpowers/brainstorm/2040-1798386721/content/profile-screen-v4.html`.

## Global Constraints

- From `core/`, before every commit: `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
- Stage file by file. Never `git add -A` / `git add .`. Never commit on `main`. Commit only after the owner's word at a gate.
- No AI in this slice: no model call, no `p` key yet. No network in any test. Tests copy `data/example` into `tmp_path`, never `~/LazyApply`.
- Text from a story file reaches a widget through `theme.styled` or `markup=False`, never as markup.
- Every module: `from __future__ import annotations`; module docstring with the design argument; ≤ ~200 lines of logic. `ingest/parser.py` (242) must end under it.
- Every test docstring names the wrong implementation it would catch.
- A save produces a file the parser loads, or writes nothing; the message names the field (spec, anti-goals).
- The `your words` block is never embedded, never in `composed_text`, never in `Evidence.body`.
- Copy fixed by the spec / v4 (verbatim): purple box `✨ Polish with AI: recommended (p)` is **not** shown this slice (no polish yet); help panel headings `What is evidence?`, `Used for`, `How to fill in`, `Important` with v4's text minus the `then p` clause; marks `✨ polished · ✎ your words only`.
- After a save: `saved, used from the next posting`. Replaces slice 1's `saved, used from the next launch` on both tabs.

## Decided while planning (raise at gate 1)

1. **File name stays when a company is renamed** (spec says rename). The file stem is half of every
   evidence id (`make_evidence_id`), so a rename re-ids every story in the file and every stored CV's
   citations go stale; the join to a position is the front matter's `company`, not the name. A new
   job file is still named `slugify(company).md`. **Confirmed by the owner, 2026-12-28.**
2. Built-in templates this slice: **High-impact work** (job) and **Side project** (project) only. The
   other 18 and the user folder are slice 4.
3. The words block is a small line format, not YAML: a line `key: text` at column 0 starts a field,
   continuation lines are indented two spaces. A hand edit that breaks one field cannot make the others
   unreadable, which YAML's all-or-nothing parse would. `-->` inside an answer is written as `-- >`.
4. The block holds every field but the title (the heading), including the tools field, which slice 3's
   check needs. It also holds `written: <hash>`: the hash of the paragraph and tags as the screen last
   wrote them. A paragraph or tags line that no longer matches was edited by hand, so the story opens as
   a hand-written one (single box) and its fields are kept untouched: the editor's text is never reverted.
5. Deleting a file's last story deletes the file (a file with no `##` block does not parse). The
   confirm says so.
6. With a Qdrant server, the reload also re-ingests into it, so search and `session.evidence` agree. A
   posting running at that moment may see the new points; in memory it keeps its own store.
7. A file changed in an editor (`o`, then back) triggers the same reload as a save.
8. Parser block errors gain the heading's line number (`northwind.md line 14: block '…' has an empty
   body`), so a hand-broken file shows "the error and the line" as the spec asks.

## Review Focus

1. Hand-edited file with comments, odd spacing or CRLF around untouched stories → saving another story leaves them byte for byte. (Task 3)
2. Story titled the same as another in the file, or a title of only punctuation → refused naming `Title`, nothing written. (Task 3)
3. File edited in an editor between open and `ctrl+s` → refused with "changed since it was opened", never overwritten. (Task 3, Task 5)
4. Reload fails (a different file hand-broken, or embedding offline) → the save stands, the old session keeps running, the status says why. (Task 7)
5. A CV stored before a story was renamed or deleted → opening it in review still works (stale-CV path), no `KeyError` from `session.evidence`. (Task 7)

---

## File structure

| File | Change | Responsibility |
|---|---|---|
| `src/lazyapply_core/ingest/front_matter.py` | create | split front matter; read kind, ai, links, dates |
| `src/lazyapply_core/ingest/blocks.py` | create | split `##` blocks (with line numbers), tags, compose text |
| `src/lazyapply_core/ingest/parser.py` | modify | orchestration only |
| `src/lazyapply_core/ingest/words.py` | create | the `your words` block: find, strip, decode, encode |
| `src/lazyapply_core/stories/__init__.py` | create | empty |
| `src/lazyapply_core/stories/templates.py` | create | `StoryTemplate`, load built-ins, paragraph and tags from fields |
| `src/lazyapply_core/story_templates/high-impact-work.md`, `side-project.md` | create | the two built-ins (ship in the wheel) |
| `src/lazyapply_core/stories/file.py` | create | read a story file; save / add / delete one story; fingerprint |
| `src/lazyapply_core/stories/sync.py` | create | position changes → front-matter rewrites, applied together |
| `src/lazyapply_core/tui/profile/evidence_menu.py` | create | words and list grouping for the evidence tab, no widgets |
| `src/lazyapply_core/tui/profile/evidence_tab.py` | create | story list + story form widget |
| `src/lazyapply_core/tui/profile/template_picker.py` | create | `a`: template, then position or project |
| `src/lazyapply_core/tui/profile/screen.py` | modify | evidence tab wiring, `D`, save on both tabs, reload request |
| `src/lazyapply_core/tui/profile/facts_tab.py` | modify | `position_origins()` |
| `src/lazyapply_core/tui/session.py`, `tui/app.py`, `tui/reload.py` (create) | modify | `reloaded`, `Reloaded` message, hand-over |
| `README.md`, `CLAUDE.md`, `docs/images/build.py` | modify | keys, structure, evidence-tab screenshot |

---

### Task 1: Split the parser; line numbers on block errors

**Files:**
- Create: `src/lazyapply_core/ingest/front_matter.py`, `src/lazyapply_core/ingest/blocks.py`
- Modify: `src/lazyapply_core/ingest/parser.py`
- Test: `tests/test_parser.py`

**Interfaces:**
- Produces: `front_matter.split(text, source_file) -> tuple[dict[str, Any], str, int]` (meta, body, line
  where the body starts); `front_matter.read_kind / read_ai / read_links / validate` (today's private
  helpers, made public in that module). `blocks.split(body, source_file, first_line) -> list[Block]`
  with `Block(title: str, raw: str, line: int)` (frozen dataclass, `line` = 1-based line of the `##`);
  `blocks.extract_tags`, `blocks.compose`, `TAGS_LINE`. `parse_evidence` signature unchanged.

- [ ] **Step 1: Failing test** in `tests/test_parser.py`:

```python
def test_an_empty_block_names_its_heading_line(self) -> None:
    """Catches line numbers counted from the body, not the file: the front matter's
    lines would be missing and the owner would look at the wrong heading."""
    text = "---\ncompany: Acme\n---\n\n## First\nprose\n\n## Empty\n"
    with pytest.raises(ParseError, match=r"x\.md line 8: block 'Empty' has an empty body"):
        parse_evidence(text, source_file="x.md")
```

- [ ] **Step 2: Run** `uv run pytest tests/test_parser.py -v` → the new test FAILS (no `line 8`); every other passes.
- [ ] **Step 3: Move code** into the two modules unchanged except the line number (empty body, slug failure, duplicate title name the line). `parser.py` keeps `ParseError`, `parse_evidence`, `_build`, `_reject_duplicate_ids`. Module docstrings: `blocks.py` says why a block is never split mid-story; `front_matter.py` says why every problem is raised.
- [ ] **Step 4: Run** full suite → PASS; `wc -l` / logic count of `parser.py` under ~200.
- [ ] **Step 5: Commit** (after gate 1) `refactor: split the evidence parser by what it reads`.

### Task 2: The `your words` block

**Files:**
- Create: `src/lazyapply_core/ingest/words.py`
- Modify: `src/lazyapply_core/ingest/parser.py` (strip the block before tags and prose)
- Test: `tests/test_words.py`, `tests/test_parser.py`

**Interfaces:**
- Produces: `Words(template: str, fields: dict[str, str], written: str)` frozen dataclass (field order
  kept; unknown keys kept as fields); `find(raw: str) -> tuple[Words | None, str]` (the block, and
  `raw` with it removed); `encode(words: Words) -> str` (the whole `<!-- your words … -->` text);
  `written_hash(paragraph: str, tags: tuple[str, ...]) -> str` (16 hex chars, `hashing.content_hash`).

- [ ] **Step 1: Failing tests** in `tests/test_words.py`:

```python
def test_encode_then_find_returns_the_same_fields(self) -> None:
    """Catches a writer and reader that disagree on continuation lines: a two-line
    answer would come back as one line plus a stray field."""
    words = Words("high-impact-work", {"problem": "slow\n\nand broken", "role": "led it"}, "ab12")
    found, rest = find(f"intro\n\n{encode(words)}\n")
    assert found == words and rest.strip() == "intro"

def test_an_unindented_line_joins_the_field_above(self) -> None:
    """Catches a reader that drops a line it cannot place: a hand edit that lost
    two spaces would silently delete part of the user's answer."""
    raw = "<!-- your words\ntemplate: t\nproblem: one\ntwo\nwritten: x\n-->"
    assert find(raw)[0].fields["problem"] == "one\ntwo"

def test_an_arrow_in_an_answer_cannot_close_the_comment(self) -> None:
    """Catches a raw `-->` in an answer ending the comment early, which would put
    the rest of the user's notes into the embedded prose."""
    assert "-->" not in encode(Words("t", {"result": "a --> b"}, "x"))[:-3]
```

and in `tests/test_parser.py`:

```python
def test_the_words_block_is_never_embedded(self) -> None:
    """Catches a parser that strips only the tags line: the raw notes would be
    searched and cited, the thing approach A exists to prevent."""
    text = "---\ncompany: Acme\n---\n\n## S\ntags: [x]\n\nPara.\n\n<!-- your words\ntemplate: t\nproblem: secret notes\nwritten: h\n-->\n"
    (ev,) = parse_evidence(text, source_file="a.md")
    assert "secret" not in ev.composed_text and ev.body == "Para."
```

- [ ] **Step 2: Run** both files → FAIL (`words` missing; parser embeds the comment).
- [ ] **Step 3: Implement** `words.py`. Key pattern at column 0: `[a-z][a-z &/-]*:`. Reserved keys: `template`, `written`. Continuation lines strip at most two leading spaces. Parser calls `find` first in `_build`; a story whose prose is empty once the block is gone is still an empty body.
- [ ] **Step 4: Run** → PASS; full suite PASS.
- [ ] **Step 5: Commit** (after gate 1) `feat: a story keeps its raw answers in a block search skips`.

### Task 3: Templates and story files

**Files:**
- Create: `src/lazyapply_core/stories/__init__.py`, `stories/templates.py`, `stories/file.py`,
  `src/lazyapply_core/story_templates/high-impact-work.md`, `story_templates/side-project.md`
- Test: `tests/test_story_templates.py`, `tests/test_story_file.py`

**Interfaces:**
- Consumes: `words.find/encode/written_hash`, `parse_evidence`, `atomic.write_text_atomic`.
- Produces:
  - `StoryTemplate(slug, name, group, kind: EvidenceKind, fields: tuple[TemplateField, ...])`,
    `TemplateField(key, label, hint, example, lines: int, use: Literal["title", "tags", "prose"])`;
    `built_in_templates() -> tuple[StoryTemplate, ...]`; `template_by_slug(slug) -> StoryTemplate | None`;
    `render(template, answers: Mapping[str, str]) -> tuple[str, tuple[str, ...]]` (paragraph = prose
    fields in template order, blank ones skipped, joined by a blank line; tags = the tags field split
    on commas, stripped, empties dropped).
  - `Story(title, tags: tuple[str, ...], paragraph, words: Words | None)`; `StoryFile(path, front: dict[str, Any], stories: tuple[Story, ...], fingerprint: str)`;
    `hand_edited(story) -> bool` (words present and `written` ≠ `written_hash(paragraph, tags)`).
  - `read_story_file(path) -> StoryFile` (raises `ParseError` as the parser does).
  - `save_story(path, story, *, replacing: str | None, expected: str) -> str` — replace the story
    titled `replacing` (or append when `None`), return the new fingerprint.
  - `delete_story(path, title, *, expected) -> str | None` — `None` when the file was removed.
  - `new_story_file(path, front: dict[str, Any], story) -> str` — refuses if `path` exists.
  - `StoryChangedError` (message `"<name> changed since it was opened; reload to see it"`),
    `StoryRefusedError(field: str, message: str)` for a save the parser would reject.

- [ ] **Step 1: Failing tests** — `tests/test_story_templates.py`: both built-ins load; High-impact work has fields in v4 order (Title, The problem, What you did, Stack & tools, Your role, Result, Tested / proved how) with exactly one `title` and one `tags` use; `render` skips a blank Result and keeps order. `tests/test_story_file.py`:

```python
def test_saving_one_story_leaves_the_others_byte_for_byte(self, tmp_path: Path) -> None:
    """Catches a writer that re-serialises the whole file: an editor's spacing,
    comments and CRLF in untouched stories would be rewritten on every save."""
    path = _copy_example(tmp_path, "northwind.md")
    original = path.read_bytes()
    sf = read_story_file(path)
    edited = dataclasses.replace(sf.stories[1], paragraph="New prose.")
    save_story(path, edited, replacing=sf.stories[1].title, expected=sf.fingerprint)
    before, after = _blocks(original), _blocks(path.read_bytes())
    assert before[0] == after[0] and before[2] == after[2] and before[1] != after[1]

def test_a_stale_fingerprint_writes_nothing(self, tmp_path: Path) -> None:
    """Catches a save that checks only that the file exists: an edit made in the
    editor meanwhile would be lost without a word."""

def test_a_duplicate_title_is_refused_naming_title(self, tmp_path: Path) -> None:
    """Catches validation after the write: the file would already hold two
    stories with one id, and the next launch would refuse to start."""
    # save a story titled like another → StoryRefusedError(field="title"), file bytes unchanged

def test_deleting_the_last_story_removes_the_file(self, tmp_path: Path) -> None:
    """Catches leaving front matter with no blocks, which the parser rejects, so
    every later launch would fail on a file the screen wrote."""

def test_a_new_file_refuses_to_overwrite(self, tmp_path: Path) -> None: ...
```

- [ ] **Step 2: Run** both → FAIL (modules missing).
- [ ] **Step 3: Implement.** Template file: YAML front matter (`name`, `group`, `kind`, `fields:` list) and a one-line body saying what it is for; read with `yaml.safe_load`, validated by pydantic. A save builds the new file text by splicing the story's span (from its `##` to the next `##` or end of file), runs `parse_evidence` on the result and the directory-wide duplicate check, then `write_text_atomic` and restores the old mode (as `profile_file.save_profile`). Story text written: `## Title`, `tags: [..]`, blank, paragraph, blank, block (when words present), blank.
- [ ] **Step 4: Run** → PASS; full suite PASS.
- [ ] **Step 5: Commit** (after gate 1) `feat: read and write one story, and the first two templates`.

**GATE 1** — stop. Show: the split's line counts, a round trip of `northwind.md` through `save_story` with a diff, a story with a block and its embedded text. Raise "Decided while planning" 1-8.

### Task 4: Evidence tab: list and form

**Files:**
- Create: `src/lazyapply_core/tui/profile/evidence_menu.py`, `tui/profile/evidence_tab.py`
- Modify: `src/lazyapply_core/tui/profile/screen.py`
- Test: `tests/test_evidence_menu.py`, `tests/test_tui_evidence.py`

**Interfaces:**
- Consumes: `read_story_file`, `hand_edited`, `template_by_slug`, `unmatched_positions`.
- Produces: `evidence_menu.Entry(group: Literal["job", "project"], heading: str, path: Path, title: str | None, mark: str, problem: str | None)`;
  `entries(evidence_dir, profile) -> tuple[Entry, ...]` (jobs first, in profile position order, then
  projects by name; a broken file is one entry with `problem` = the parse error; a job file whose
  company matches no position gets `problem="no matching position in hard facts"`; a position with no
  file gets an entry with `path` = the file it would be and `problem="no evidence yet: press a"`).
  `HELP_EVIDENCE: str`. `EvidenceTab(VerticalScroll)` with `show(entry, story_file)`,
  `values() -> Story | FieldError`, `dirty() -> bool`; messages `EvidenceTab.Picked(entry)`.

- [ ] **Step 1: Failing tests** — `test_evidence_menu.py`: example dir → entries grouped Northwind, Orchid, then Lazy Apply; a hand-broken file is listed with its error, not raised; a renamed position shows both warnings. `test_tui_evidence.py` (pilot): `v` → list shows three groups; picking a story with a block shows one `TextArea` per template field (What you did tallest); picking a hand-written example story shows title, tags and one box; a `hand_edited` story opens as one box with the note `paragraph edited outside lazyapply; your fields are kept`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Replace slice 1's `#evidence` list and `EVIDENCE_NOTE`. Help panel on the right as on the facts tab. Fields: placeholder `e.g. …` from the template's `example`, hint under the box. `o` opens the selected story's file (folder when none).
- [ ] **Step 4: Run** → PASS; full suite PASS.

### Task 5: Save, add, delete

**Files:**
- Create: `src/lazyapply_core/tui/profile/template_picker.py`
- Modify: `tui/profile/screen.py`, `tui/profile/evidence_tab.py`
- Test: `tests/test_tui_evidence_save.py`

**Interfaces:**
- Consumes: `save_story`, `new_story_file`, `delete_story`, `render`, `built_in_templates`, `Confirm`.
- Produces: `TemplatePicker(ModalScreen[Pick | None])`, `Pick(template: StoryTemplate, position: Position | None, project: Path | None, new_project: dict[str, str] | None)`;
  `ProfileScreen` posts `ProfileSaved()` (app-level message, Task 7 consumes it) after every successful write on either tab.

- [ ] **Step 1: Failing pilot tests**: edit "What you did", `ctrl+s` → file's paragraph and block changed, other stories byte-equal, notify `saved, used from the next posting`; blank title → status `Title: …`, file unchanged; `a` → High-impact work → Northwind → form with job front matter copied (no company/date fields typed); `a` → Side project → new project (name, year, tagline, link) → new `<slug>.md`; `D` → confirm `delete "<title>"?` (and `… and its file, the last story in it?`) → gone; `esc` with typing asks `leave without saving?`; file changed in editor then `ctrl+s` → status names the change, file untouched.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** A job story for a position with no file creates `slugify(company).md` with `company`, `role`, `start`, `end` from hard facts. A project file name that exists for another project is refused naming `Name`. Save on the facts tab also posts `ProfileSaved`.
- [ ] **Step 4: Run** → PASS; full suite PASS.

**GATE 2** — stop. Live run on a scratch home (`LAZYAPPLY_HOME=/tmp/…`, `init`, sample copied): owner adds, edits, deletes stories and opens one in the editor. Commit Tasks 4-5 after the word: `feat: write, change and delete stories from the evidence tab`.

### Task 6: Positions and evidence stay in step (1a)

**Files:**
- Create: `src/lazyapply_core/stories/sync.py`
- Modify: `tui/profile/facts_tab.py`, `tui/profile/screen.py`
- Test: `tests/test_story_sync.py`, `tests/test_tui_profile_sync.py`

**Interfaces:**
- Consumes: `read_story_file`, `profile_file.save_profile`.
- Produces: `FactsTab.position_origins() -> list[int | None]` (index in the profile as last read, `None`
  for a card added since); `plan_sync(evidence_dir, old: Profile, new: Profile, origins) -> SyncPlan`,
  `SyncPlan(rewrites: tuple[tuple[Path, str], ...], orphaned: tuple[Path, ...])` (new full text per
  changed file; files of deleted positions); `apply_together(writes: Sequence[tuple[Path, str | None]]) -> None`
  (`None` deletes; every new text is written to a temp file first, then replaced in turn; any failure
  restores every file already replaced from its saved bytes and re-raises).

- [ ] **Step 1: Failing tests**: Northwind's title changed → only `role:` line of `northwind.md` changes, the rest byte-equal; company renamed to `Northwind Group` → `company:` rewritten, file name kept (decision 1), the position still has its stories (`unmatched_positions` empty); a value needing YAML quotes (`Acme: Labs`) round-trips; the second replace failing (monkeypatch `os.replace` to raise once) leaves profile.json and both files as they were; deleting a position with a file → screen asks `delete its stories too?` — `y` deletes the file in the same group, `n` keeps it (warning on the evidence tab), `esc` cancels the save.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Rewrite only the `company`, `role`, `start`, `end` lines of the front matter (each value through `yaml.safe_dump({key: value})`); a key the file lacks is appended inside the front matter. `profile.json` joins the same `apply_together` group, so the fingerprint check runs before anything is written.
- [ ] **Step 4: Run** → PASS; full suite PASS.

### Task 7: Changes reach the running TUI (2b)

**Files:**
- Create: `src/lazyapply_core/tui/reload.py`
- Modify: `tui/session.py`, `tui/app.py`, `tui/profile/screen.py`, `tui/queue.py` (kick after a hand-over), `tui/dashboard.py`
- Test: `tests/test_tui_reload.py`

**Interfaces:**
- Consumes: `ProfileSaved`, `load_profile`, `load_evidence_if_any`, `open_store` / `ingest`, `retuned`.
- Produces: `reloaded(session: Session) -> Session` (new profile, evidence and a store; deps replaced
  with `dataclasses.replace(deps, store=…)`; nothing else rebuilt; raises the `USER_ERRORS` it meets);
  `Reloaded(session)` and `ReloadFailed(text)` messages; `ReloadRunner(background)` with `request(session)`
  coalescing: a request while one runs schedules exactly one more after it.

- [ ] **Step 1: Failing tests**: a save on the evidence tab → after the reload `app.session.evidence` holds the new story and `queue`/`reviser`/dashboards hold the same new session; a job already running keeps the evidence dict it started with; a settings change during a reload is not lost (the hand-over applies `retuned(new, app.session.settings)`); a hand-broken other file → `ReloadFailed`, old session kept, status `saved; not in use yet: <error>`; a CV stored before a story was deleted still opens in review; first evidence ever saved → queue kicks a waiting job; embedder call count proves only the changed story was embedded.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** In memory: a new store from `open_store`. Server: `ingest` into the existing store (decision 6). `NO_EVIDENCE` drops "(new files are read at the next start)". `SAVED` becomes `saved, used from the next posting`. The profile screen's file check on return from the editor posts `ProfileSaved` when a file moved (decision 7).
- [ ] **Step 4: Run** → PASS; full suite PASS.

### Task 8: Docs and screenshots

**Files:**
- Modify: `README.md`, `CLAUDE.md`, `docs/images/build.py`, `data/example/EVIDENCE.md` or `scaffold.py`'s evidence guide (whichever describes the format), `.claude/rules/code-style.md` (drop `ingest/parser.py` from "owing a split")

- [ ] **Step 1:** README: the evidence tab, its keys (`a`, `D`, `ctrl+s`, `o`), saves used from the next posting. CLAUDE.md: `stories/`, `ingest/words.py`, `tui/profile/evidence_*`, roadmap step 5 slice 2 built. Evidence guide: the `your words` block, and that hand edits are kept.
- [ ] **Step 2:** `build.py` takes the evidence tab on `data/example`; run it, look at every image.
- [ ] **Step 3:** Full gate command + `uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --top-k 5 --data-dir ../data/example --out /tmp/check.pdf` (the parser changed what is embedded); open it.

**GATE 3** — stop. Live run with a scratch home, then the owner's real-profile load check (each real profile loads unchanged: same evidence ids, same `composed_text` hashes before and after the split; the controller does not read `~/LazyApply`). Commits for Tasks 6, 7, 8 after the word; push `-u`, PR `--base main`, never merge.
