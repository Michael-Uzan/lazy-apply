# Profile screen, slice 1 (hard-facts tab) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A TUI screen, opened with `f` (and `v`) from the dashboard, that fills and changes every hard
fact in `profile.json` with no AI, plus the schema changes the spec gives slice 1.

**Architecture:** `profile.json` stays the only copy. A new `profile_file.py` writes it (atomic, keeps
keys the model does not know, refuses if the file changed since it was read). A pure
`tui/profile/facts_menu.py` holds the words and turns the form's strings into a `Profile` or one
error naming the field. Textual widgets in `tui/profile/` only show and collect. The TUI starts even
with no evidence, and then opens on this screen.

**Tech Stack:** Python 3.12, pydantic v2, Textual, Jinja2, pytest (pilot via `tui_fixtures.drive`).

**Spec:** `docs/superpowers/specs/2026-12-27-profile-screen-design.md` (slice 1 only). Look: mockup v4,
`.superpowers/brainstorm/2040-1798386721/content/profile-screen-v4.html`.

## Global Constraints

- From `core/`, before every commit: `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
- Stage file by file. Never `git add -A` / `git add .`. Never commit on `main`. Commit only after the owner's word at a gate.
- No AI anywhere in this slice. No network in any test. Tests use `data/example` copies in `tmp_path`, never `~/LazyApply`.
- Text from `profile.json` reaches a widget through `theme.styled` or `markup=False`, never as markup.
- Every module: `from __future__ import annotations`; a module docstring with the design argument; ≤ ~200 lines of logic.
- Every test docstring names the wrong implementation it would catch.
- Copy fixed by the spec (use verbatim):
  - banner: `🔒 NO AI ON THIS TAB.` + `This is your CV's skeleton. Everything here goes onto the CV exactly as you type it.`
  - stack box: `⚠ Only tools you really know. Each one is on every CV, and an interviewer may ask about any of them.` / `Not a keyword list. Missing one a posting wants? Add the story where you used it, not the word.`
  - after save in this slice: `saved, used from the next launch`
- Link cap: 5. Template version: bump `TEMPLATE_VERSION` 7 → 8.

## Decided while planning (raise at gate 1)

1. The link cap lives in `domain/profile.py` as `MAX_LINKS = 5`, not in `config.py` as the spec says:
   `domain/` imports no sibling, and `Profile` must enforce it so a hand edit is caught.
2. `init` stops asking for location (it is optional now). `--location` stays as an option.
3. The empty-evidence start is decided by "no `.md` in the evidence folder", not "no positions and no
   evidence": with no evidence the queue cannot run anything, whatever the positions say.
4. Slice 1 warns, on the hard-facts tab, about a position with no evidence file (by
   `slugify(company)`). Renaming a company in this slice would otherwise drop its stories silently;
   the rewrite of front matter (1a) is slice 2.

## Review Focus

1. `profile.json` changed in an editor while the screen is open, then `ctrl+s` → refuse, say so, offer reload; never overwrite. (Task 3, Task 5)
2. Keys the model doesn't know (a hand-added `"notes"`) → kept on save, not silently dropped. (Task 3)
3. An emptied optional field (phone, a website, honours) → omitted, not `""` failing `HttpUrl`. (Task 4)
4. Hebrew/accented names → written as themselves (`ensure_ascii=False`), loaded back equal. (Task 3)
5. A bad date in the 2nd position → error says `Positions 2 · From`, form keeps what was typed. (Task 4, Task 5)

---

## File structure

| File | Change | Responsibility |
|---|---|---|
| `src/lazyapply_core/domain/profile.py` | modify | `Education.honours`, `location` optional, `MAX_LINKS` |
| `src/lazyapply_core/templates/cv.html.j2` | modify | honours after the degree |
| `src/lazyapply_core/compose/keys.py` | modify | `TEMPLATE_VERSION = 8` |
| `src/lazyapply_core/evaluate/render.py` | modify | no `Location:` line when empty; honours in education |
| `src/lazyapply_core/cli/init.py`, `cli/profile.py` | modify | help text; no location question; no empty location echo |
| `src/lazyapply_core/profile_file.py` | create | read fingerprint, write `profile.json` safely |
| `src/lazyapply_core/ingest/profile.py` | modify | `unmatched_positions` |
| `src/lazyapply_core/ingest/loader.py` | modify | `has_evidence` |
| `src/lazyapply_core/tui/profile/__init__.py` | create | empty |
| `src/lazyapply_core/tui/profile/facts_menu.py` | create | words, hints, placeholders, help; form → `Profile` |
| `src/lazyapply_core/tui/profile/facts_tab.py` | create | the hard-facts form widget |
| `src/lazyapply_core/tui/profile/screen.py` | create | `ProfileScreen`: tabs, `o`, save, reload, error view |
| `src/lazyapply_core/tui/dashboard.py`, `tui/app.py`, `tui/queue.py`, `cli/tui.py` | modify | keys, empty start |
| `README.md`, `CLAUDE.md`, `.gitignore` | modify | keys, structure, `.superpowers/` |

---

### Task 1: Schema: honours, optional location, link cap

**Files:**
- Modify: `src/lazyapply_core/domain/profile.py`
- Test: `tests/test_profile.py`

**Interfaces:**
- Produces: `Education.honours: str = ""`; `Profile.location: str = ""`; `MAX_LINKS: int = 5`
  (exported from `lazyapply_core.domain`); `Profile` raises a `ValidationError` on `links` past it.

- [ ] **Step 1: Write the failing tests** in `tests/test_profile.py`, class `TestHardFactsSchema`:

```python
def test_honours_is_optional_and_kept(self) -> None:
    edu = Education(degree="B.Sc", institution="Technion", graduated="2018-06", honours="cum laude")
    assert edu.honours == "cum laude"
    assert Education(degree="B.Sc", institution="Technion", graduated="2018-06").honours == ""

def test_location_may_be_left_out(self) -> None:
    raw = json.loads((EXAMPLE / "profile.json").read_text())
    del raw["location"]
    assert Profile.model_validate(raw).location == ""

def test_a_sixth_link_is_refused_naming_links(self, tmp_path: Path) -> None:
    raw = json.loads((EXAMPLE / "profile.json").read_text())
    raw["links"] = [{"label": f"L{i}", "url": f"https://e{i}.example"} for i in range(MAX_LINKS + 1)]
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(raw))
    with pytest.raises(ParseError, match="links"):
        load_profile(path)

def test_five_links_load(self) -> None: ...  # MAX_LINKS links → loads, len == 5
```

- [ ] **Step 2: Run** `uv run pytest tests/test_profile.py -k HardFactsSchema -v` → FAIL (`honours` unexpected / location required / 6 links accepted).
- [ ] **Step 3: Implement.** `links: tuple[Link, ...] = Field(default=(), max_length=MAX_LINKS)`; `MAX_LINKS` docstring: header stays one line with email + phone + 5 links at the current font (measured at gate 1, see Task 2 step 4). Module docstring: one paragraph on why location became optional (not printed; only answers relocation and permit lines).
- [ ] **Step 4: Run** the file → PASS. Full suite: `uv run pytest` → PASS.
- [ ] **Step 5: Commit** (after gate 1) `feat: honours, optional location and a link cap on the profile`.

### Task 2: Honours on the CV and in the facts; location and init fixes

**Files:**
- Modify: `templates/cv.html.j2`, `compose/keys.py`, `evaluate/render.py`, `cli/init.py`, `cli/profile.py`
- Test: `tests/test_assemble.py`, `tests/test_render.py`, `tests/test_cli_init.py`

**Interfaces:**
- Consumes: Task 1's `Education.honours`, `Profile.location`.

- [ ] **Step 1: Write the failing tests.**

```python
# test_assemble.py
def test_honours_follow_the_degree(self, profile, content) -> None:
    with_honours = profile.model_copy(update={"education": (profile.education[0].model_copy(update={"honours": "cum laude"}),)})
    education = re.split(r"<h2>Education</h2>", assemble(with_honours, content))[1]
    assert line(education, "entry-head") == "Technion | 2018 | B.Sc, Computer Science, cum laude"

def test_no_honours_adds_no_comma(self, profile, content) -> None: ...  # unchanged line, no trailing ", "

# test_render.py
def test_omits_the_location_line_when_empty(self, profile) -> None:
    assert "Location" not in render_facts(profile.model_copy(update={"location": ""}))
def test_includes_honours_in_education(self, profile) -> None: ...  # "cum laude" in render_facts

# test_cli_init.py
def test_init_does_not_ask_for_location(...) -> None: ...  # prompts answered without a location line; profile.location == ""
def test_location_help_does_not_claim_it_is_printed(...) -> None:
    assert "Printed on the CV" not in <init --help output for --location>
```

The existing `("--location", "  ", "--location: cannot be empty")` case: an empty `--location` given
explicitly stays refused (an option given is an answer); keep that test.

- [ ] **Step 2: Run** them → FAIL.
- [ ] **Step 3: Implement.** Template: `{{ item.degree }}{% if item.honours %}, {{ item.honours }}{% endif %}`. `TEMPLATE_VERSION = 8` with a docstring line (honours). `render_facts`: location line only when set; `- {degree}, {honours}, {institution} (graduated …)` when honours set. `init`: remove `location` from `_QUESTIONS`; help `"Where you live. Not printed; used for relocation and permit lines."`. `cli/profile.py`: echo location only when set.
- [ ] **Step 4: Measure the cap.** Render `data/example` with 5 links whose labels are `LinkedIn`, `GitHub`, `Website`, `Portfolio`, `Behance`, plus a phone:
  `uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --top-k 5 --data-dir <tmp copy> --out /tmp/check.pdf`; open it; the contact line must be one line. If it wraps, lower `MAX_LINKS` and say so at the gate.
- [ ] **Step 5: Run** `uv run pytest` → PASS. Commit (after gate 1) `feat: print honours, drop the location question`.

### Task 3: Write `profile.json` safely

**Files:**
- Create: `src/lazyapply_core/profile_file.py`
- Modify: `src/lazyapply_core/ingest/profile.py`
- Test: `tests/test_profile_file.py`, `tests/test_profile.py`

**Interfaces:**
- Produces:
  - `fingerprint(path: Path) -> str` — `content_hash` of the file's bytes.
  - `class ProfileChangedError(Exception)` — message: `profile.json changed since it was opened; reload to see it`.
  - `save_profile(path: Path, profile: Profile, *, expected: str) -> str` — raises `ProfileChangedError` if `fingerprint(path) != expected`; writes with `write_text_atomic`; returns the new fingerprint.
  - `unmatched_positions(profile: Profile, evidence: Iterable[Evidence]) -> tuple[Position, ...]` in `ingest/profile.py` — positions whose `slugify(company)` is no evidence's `position_id`, in profile order.

- [ ] **Step 1: Write the failing tests** (`tests/test_profile_file.py`, on a copy of the example in `tmp_path`):

```python
def test_round_trip_keeps_every_fact(tmp_path) -> None:
    path = copy_example_profile(tmp_path)
    before = load_profile(path)
    save_profile(path, before, expected=fingerprint(path))
    assert load_profile(path) == before

def test_unknown_keys_survive_a_save(tmp_path) -> None:  # raw["notes"] = "keep me" → still there after save
def test_a_file_changed_since_opening_is_not_overwritten(tmp_path) -> None:
    path = copy_example_profile(tmp_path); seen = fingerprint(path)
    path.write_text(path.read_text().replace("Dana Levi", "Dana L."))
    with pytest.raises(ProfileChangedError):
        save_profile(path, load_profile(path), expected=seen)
    assert "Dana L." in path.read_text()
def test_non_ascii_is_written_as_itself(tmp_path) -> None:  # name "דנה לוי" → literal in the file, loads back equal
def test_empty_defaults_are_left_out_of_the_file(tmp_path) -> None:  # honours "" and phone "" not written as keys
def test_returns_the_new_fingerprint(tmp_path) -> None:  # second save with the returned value succeeds

# test_profile.py
def test_unmatched_positions_names_those_with_no_evidence(self) -> None:
    profile = load_profile(EXAMPLE / "profile.json")
    renamed = profile.model_copy(update={"positions": (profile.positions[0].model_copy(update={"company": "Northwind Ltd"}), profile.positions[1])})
    evidence = load_evidence_dir(EXAMPLE / "evidence")
    assert [p.company for p in unmatched_positions(renamed, evidence)] == ["Northwind Ltd"]
```

- [ ] **Step 2: Run** → FAIL (module missing).
- [ ] **Step 3: Implement.** Dump with `profile.model_dump(mode="json", exclude_defaults=True)`, then lay it over the file's current raw JSON so unknown keys stay, model keys first in model order, `indent=2`, `ensure_ascii=False`, trailing newline. Module docstring: why a fingerprint (the file is the truth and an editor may hold it), why unknown keys are kept.
- [ ] **Step 4: Run** → PASS; `uv run pytest` → PASS.
- [ ] **Step 5: GATE 1.** Stop. Show: the diff of Tasks 1-3, the measured PDF header, a round-trip of the example file (`git diff --no-index` before/after). Explain "Decided while planning". Commit each task only after the word.

### Task 4: The form's words and its parsing (pure)

**Files:**
- Create: `src/lazyapply_core/tui/profile/__init__.py`, `src/lazyapply_core/tui/profile/facts_menu.py`
- Test: `tests/test_facts_menu.py`

**Interfaces:**
- Consumes: Task 1's `Profile`, `MAX_LINKS`.
- Produces:
  - `SECTIONS: tuple[Section, ...]` — `Section(key, title, help)`; keys in order `contact, positions, education, stack, looking_for, links, hobbies`.
  - `FIELDS: Mapping[str, FieldWords]` — `FieldWords(label, placeholder, hint)` keyed by the field's last part (`"name"`, `"title"`, `"honours"`, …). Placeholders and hints as in mockup v4.
  - `HELP: Mapping[str, str]` — the right-panel text per tab (`"facts"`), as in v4: what hard facts are, why no AI, how to fill in, important.
  - `BANNER`, `STACK_WARNING` — the spec's copy.
  - `form_from(profile: Profile) -> dict[str, Any]` — the profile as the form's raw dict (strings; `None` urls as `""`).
  - `to_profile(form: Mapping[str, Any], *, profile_id: str) -> Profile | FieldError` — drops empty optional strings, validates through `Profile`, and on failure returns the first error.
  - `@dataclass(frozen=True) class FieldError: field: str; message: str` — `field` is a dotted path, `message` starts with the readable name: `"Positions 2 · From: …"`.
  - `readable(path: str) -> str` — `"positions.1.start"` → `"Positions 2 · From"`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_the_example_round_trips_through_the_form() -> None:
    profile = load_profile(EXAMPLE / "profile.json")
    assert to_profile(form_from(profile), profile_id=profile.profile_id) == profile

def test_an_empty_website_is_no_website() -> None:  # positions[0]["url"] = "" → Position.url is None, no error
def test_empty_honours_and_phone_are_omitted() -> None:  # "" → defaults, no error
def test_a_bad_date_names_the_position_and_the_field() -> None:
    form = form_from(example()); form["positions"][1]["start"] = "march 2019"
    error = to_profile(form, profile_id="dana-levi")
    assert isinstance(error, FieldError)
    assert error.field == "positions.1.start" and error.message.startswith("Positions 2 · From")
def test_a_bad_email_names_email() -> None: ...
def test_a_sixth_link_names_links() -> None: ...  # message starts "Links"
def test_every_field_the_form_shows_has_words() -> None:
    """Catches a field added to the form with no label, placeholder or hint."""
    for key in flatten_keys(form_from(example())):
        assert key in FIELDS
```

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** `to_profile` reuses `Profile.model_validate`; no rule is written twice (same stance as `init._problem`). The readable name is the section title plus a 1-based index plus `FIELDS[last].label`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** (after gate 2) `feat: words and parsing for the hard-facts form`.

### Task 5: The profile screen and its hard-facts tab

**Files:**
- Create: `src/lazyapply_core/tui/profile/facts_tab.py`, `src/lazyapply_core/tui/profile/screen.py`
- Test: `tests/test_tui_profile.py` (pilot, `Harness` over a copy of the example in `tmp_path`)

**Interfaces:**
- Consumes: Task 3 `fingerprint`, `save_profile`, `ProfileChangedError`, `unmatched_positions`; Task 4 everything; `Session` (`settings.profile_path`, `settings.evidence_dir`, `evidence`, `opener`).
- Produces: `ProfileScreen(session: Session, tab: Literal["facts", "evidence"])`. Bindings:
  `1` facts, `2` evidence, `ctrl+s` save, `o` open the file behind the tab, `esc` back.
  `FactsTab(form: dict[str, Any])` with `.values() -> dict[str, Any]` and `.show_error(error: FieldError)`.

Layout as v4: banner on top, section list left, scrolling form centre, help right, footer of keys.
Positions, education, looking-for and links have `+ add` and a delete per card; links show
`n of {MAX_LINKS}` and hide `+ add` at the cap, with the hint that links print in the CV header and a
one-line preview of that header (`email | phone | label | label …`, built from `contact_items`). Stack is chips: typing + `enter` adds, a chip's `×`
removes. Each position with no evidence file shows `no evidence file for this job yet` (Task 3's
`unmatched_positions`). Inputs use the placeholders from `FIELDS`; hobbies is a `TextArea`.

The evidence tab in this slice is read-only: the evidence files by name, with
`Editing stories comes next. Press o to open the evidence folder.`; `o` reveals the folder.

On `o` the screen records the fingerprint, calls `session.opener.open(profile_path)`, and rereads
the file when the screen resumes (`on_screen_resume`). A file that no longer loads shows the
`ParseError` message in place of the form, with `o` to open it again.

- [ ] **Step 1: Write the failing pilot tests:**

```python
def test_save_writes_the_typed_headline(tmp_home_example) -> None:  # type in Headline, ctrl+s → load_profile(...).headline == typed; notification "saved, used from the next launch"
def test_a_bad_date_is_refused_and_named(...) -> None:  # positions 2 start "march" → file unchanged, error text contains "Positions 2 · From", typed text still in the input
def test_a_file_changed_outside_is_not_overwritten(...) -> None:  # edit the file on disk after mount, ctrl+s → file keeps the outside edit, message names reload
def test_o_opens_profile_json_and_rereads_it_on_return(...) -> None:  # opener.calls == [("open", str(profile_path))]; change file; resume → new value shown
def test_a_broken_file_shows_the_error_not_the_form(...) -> None:  # write "{" then resume → screen text contains "is not valid JSON"
def test_the_link_counter_stops_at_the_cap(...) -> None:  # add links up to MAX_LINKS → "+ add link" not shown, "5 of 5"
def test_a_position_without_evidence_is_flagged(...) -> None:  # rename Northwind's company, save → flag shown on that card
def test_profile_text_is_not_read_as_markup(...) -> None:  # name "[bold]Dana[/bold]" shown literally
def test_the_banner_says_no_ai(...) -> None:  # BANNER text on screen
```

- [ ] **Step 2: Run** `uv run pytest tests/test_tui_profile.py -v` → FAIL.
- [ ] **Step 3: Implement** `facts_tab.py` (widgets only) and `screen.py` (tabs, save, `o`, reload, error view). The screen decides nothing `facts_menu` or `profile_file` decides.
- [ ] **Step 4: Run** → PASS; full gates → PASS.
- [ ] **Step 5: GATE 2.** Stop. Run `uv run lazyapply tui --fake --data-dir <tmp copy of ../data/example>` with `LAZYAPPLY_HOME` set to a scratch folder; show the hard-facts tab, a save, a refused bad date, `o`. Commit Tasks 4-5 only after the word.

### Task 6: Dashboard keys, and starting with no evidence

**Files:**
- Modify: `tui/dashboard.py`, `tui/app.py`, `tui/queue.py`, `cli/tui.py`, `ingest/loader.py`
- Test: `tests/test_tui_profile.py`, `tests/test_loader.py`, `tests/test_tui_dashboard.py`

**Interfaces:**
- Consumes: Task 5 `ProfileScreen`.
- Produces: `has_evidence(directory: Path) -> bool` in `ingest/loader.py` (folder exists and holds a `*.md`).
  Dashboard bindings `f` → `ProfileScreen(session, "facts")`, `v` → `ProfileScreen(session, "evidence")`, both in the footer text.

- [ ] **Step 1: Write the failing tests:**

```python
def test_f_and_v_open_the_profile_screen_on_their_tab(...) -> None: ...
def test_has_evidence_is_false_for_an_empty_or_missing_folder(tmp_path) -> None: ...
def test_with_no_evidence_the_app_opens_on_hard_facts(...) -> None:  # session.evidence == {} → screen is ProfileScreen, tab facts
def test_with_no_evidence_a_queued_job_stays_queued(...) -> None:  # add a job, mount → job.state == QUEUED after a pause
def test_with_no_evidence_paste_says_to_add_evidence_first(...) -> None:  # n → notification "add your evidence first: press v"; no job added
```

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** `cli/tui.py`: `evidence = {…} if has_evidence(dir) else {}` and `build_deps(..., search=bool(evidence))`. `QueueRunner.kick` returns at once when the session has no evidence (one guard, so retry and resume are covered too). `app.on_mount` pushes `ProfileScreen(session, "facts")` over the dashboard when there is no evidence. Dashboard `n` refuses with the message above.
- [ ] **Step 4: Run** → PASS; full gates → PASS.
- [ ] **Step 5: Commit** (after gate 3) `feat: open the profile screen from the dashboard, and start with no evidence`.

### Task 7: Docs, and the whole slice end to end

**Files:**
- Modify: `README.md` (TUI keys `f`/`v`, one sentence on the hard-facts tab), `CLAUDE.md` (structure: `profile_file.py`, `tui/profile/`; Roadmap: profile screen slice 1 built), `.gitignore` (`.superpowers/`), `src/lazyapply_core/evidence_guide.md` only if it says something now wrong.

- [ ] **Step 1:** Make the edits. Check the diff against `README.md`, `CLAUDE.md`, `.claude/rules/`.
- [ ] **Step 2:** Full gates from `core/` → PASS. CV check: `uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --top-k 5 --data-dir ../data/example --out /tmp/check.pdf`; open it.
- [ ] **Step 3:** From scratch: `LAZYAPPLY_HOME=<scratch> uv run lazyapply init` (no location asked), then `uv run lazyapply tui --fake` → opens on hard facts; fill, save, quit, `uv run lazyapply profile list` shows it.
- [ ] **Step 4: GATE 3.** Stop. Show the run and the docs diff. After the word: commit, push `feat/profile-screen`, open the PR (`--base main`), never merge.
