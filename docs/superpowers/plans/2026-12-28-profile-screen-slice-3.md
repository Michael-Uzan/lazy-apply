# Profile screen, slice 3 (polish) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `p` turns a story's plain answers into clear prose, asks about what is vague, and code refuses
any draft that says something the owner did not.

**Architecture:** A new `polish/` stage (protocol, Claude and fake implementations, prompt, schema)
returns a draft and questions. A pure `polish/check.py` compares the draft with the owner's words, using
the CV's own rules from `compose/verify/`. A pushed `PolishScreen` runs the question loop on
`Background`; `evidence_pane.py` (192 logic lines) gains only a call into `polish_flow.py`. The `your
words` block gains one line, `polished:`, which is all the state there is.

**Tech Stack:** Python 3.12, pydantic v2, Textual, pytest (pilot via `tui_fixtures.drive`).

**Spec:** `docs/superpowers/specs/2026-12-27-profile-screen-design.md` ("Polish", "Storage — approach
A", slice 3). Look: mockup v4 §2 and §3, `.superpowers/brainstorm/2040-1798386721/content/profile-screen-v4.html`.

## Global Constraints

- From `core/`, before every commit: the whole suite, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`. The suite may be split into parallel shards by file, never reduced.
- Stage file by file. Never commit on `main`. Commit only after the owner's word at a gate.
- No network and no real home in any test. Model calls go through an injected `client=` or `FakePolisher`.
- Prompt text only in `polish/prompts.py`; numbers are formatted in from constants.
- Telemetry records counts, never the story, the draft or an answer.
- Text from a file or a model reaches a widget as a value, a `Text` or `markup=False`, never as markup.
- Every module: `from __future__ import annotations`, a docstring with the design argument, ≤ ~200 lines of logic. `evidence_pane.py` must not pass 200.
- Every test docstring names the wrong implementation it would catch.
- The check reads the owner's words only: never the posting, never another story.
- Copy fixed by the spec / v4: `✨ Polish with AI: recommended (press p)`; marks `✨ polished · ✎ your words only`; `✎ changed since polish`; polish keys `tab next answer   r redraft with my answers   a accept draft   e edit draft by hand   esc keep my words, no polish`.

## Decided while planning (owner: correct any of these)

1. **"I don't know" is not written into a field.** The spec writes every answer into its field, and
   until a draft is accepted the fields *are* the searched paragraph, so "I don't know" would be
   embedded and could be cited. An answer that is only a non-answer (closed list: don't know, not sure,
   no number, none, n/a, skip…) is told to the model, so it stops asking, and stored nowhere.
2. **Saving a polished story keeps the polished paragraph.** Today the form rebuilds the paragraph from
   the answers on every save; that would silently replace the polish. Changed answers give `✎ changed
   since polish`; `p` polishes again, and a new key, `u`, goes back to the plain answers.
3. **Model: `claude-opus-5`, as its own setting `polish_model`.** Same reason as extraction: it runs a few
   times per story, and every later verdict and bullet stands on the result.
4. **`a` (accept) writes the file at once.** `esc` writes nothing: answers already given are in the
   form, unsaved, and `ctrl+s` keeps them.
5. **Tags cannot fail the check; code builds them.** The owner's own tools first, then the draft's tags
   whose every word the owner used. Anything else is dropped.
6. **The check is stricter than the CV's in two places.** A year must be in the owner's words (on a CV,
   dates come from the profile), and a spelled number counts ("three teams"), with "3" and "three" equal.
7. **A hand-written or hand-edited story:** `p` puts the paragraph into the main field (`what you did` /
   `what you built`). For a hand-edited story it replaces the old answers (owner, gate 2: a number
   corrected in the file must not come back). The file changes only on accept.
8. **Known limits, not fixed here:** the check cannot read negation ("I did not lead it" supports
   "led"), and it misses a tool that opens a sentence (`terms.py` says why). The owner reads the draft
   before accepting it.

## Review Focus

1. The file is edited in an editor while the polish screen is open → accept is refused with "changed since it was opened"; the draft stays on screen. (Task 5)
2. `esc` during a model call, then `p` on another story → the late answer is dropped, never shown on the second story. (Task 4)
3. Claude not logged in, or usage limit reached → one line on the polish screen; answers typed so far stay; `r` tries again. (Task 4)
4. Notes with accents, other capitals, `30%` or `1,200` → a faithful draft passes. (Task 2)
5. A story with almost nothing written → questions, and an empty or one-line draft; an empty draft cannot be accepted. (Task 4)

---

## File structure

| File (under `src/lazyapply_core/`) | Change | Responsibility |
|---|---|---|
| `ingest/words.py` | modify | `Words.polished`, reserved key, `answers_hash` |
| `stories/polished.py` | create | polish state of a story; accept a draft; back to own words |
| `compose/verify/figures.py` | create | numbers and durations in a text that no source has, moved from `prose.py` |
| `compose/verify/levels.py` | create | level claims, the shape of `claims.py` |
| `polish/base.py`, `schema.py`, `prompts.py`, `claude.py`, `fake.py`, `__init__.py` | create | the stage: protocol, wire shape, prompt, two implementations, `build_polisher` |
| `polish/request.py` | create | `PolishRequest`, `Draft`, `Question`; brief layout; model answer → `Draft` |
| `polish/answers.py` | create | non-answers; merging an answer into its field |
| `polish/check.py` | create | `check_draft` |
| `config.py`, `service/deps.py` | modify | `polish_model`, `MAX_POLISH_QUESTIONS = 3`; `Deps.polisher`, `PolishError` in `USER_ERRORS` |
| `service/polish.py` | create | one draft and its check, for any caller |
| `tui/profile/polish_screen.py`, `polish_menu.py` | create | the loop's widgets; its words, no widgets |
| `tui/profile/polish_flow.py` | create | story in the form → request; accepted draft → file |
| `tui/profile/evidence_tab.py`, `evidence_menu.py`, `evidence_form.py`, `evidence_pane.py`, `screen.py` | modify | keep the polish on save, marks, purple box, `p`, `u` |

---

### Task 1: A story remembers it was polished

**Files:** Modify `ingest/words.py`, `tui/profile/evidence_tab.py`, `evidence_menu.py`, `evidence_form.py`; create `stories/polished.py`. Tests: `tests/test_words.py`, `tests/test_story_polished.py`, `tests/test_tui_evidence_save.py`, `tests/test_evidence_menu.py`.

**Interfaces — produces:**
- `Words(template, fields, written, polished: str = "")`; `polished:` is written after `written:` only when set; `answers_hash(fields: Mapping[str, str]) -> str` (sorted keys, blank fields skipped).
- `PolishState = Literal["own", "polished", "changed"]`; `polish_state(story: Story) -> PolishState` (a hand-edited story is `own`); `accept(story, paragraph, tags) -> Story`; `own_words(story, template) -> Story`. Both return a stamped story.
- `evidence_menu.mark_of(story) -> str`: `✨` or `✎`.

- [ ] **Step 1: Failing tests**

```python
def test_a_block_written_before_polish_existed_reads_as_own_words() -> None:
    """Catches a reader that needs the new line: every story saved last week would break."""
    # block with no `polished:` → Words.polished == "" and polish_state == "own"

def test_saving_a_polished_story_keeps_the_polished_paragraph(tmp_path) -> None:
    """Catches the form rebuilding the paragraph from the answers on every save: fixing one
    typo in the title would silently replace the polished prose."""
    # accept a draft on add_templated's story; change the title; ctrl+s
    # → paragraph and tags on disk are the draft's, state "polished"

def test_a_changed_answer_marks_the_story_changed_and_keeps_the_prose(tmp_path) -> None:
    """Catches a mark computed from the paragraph alone, which would go on saying ✨ over
    answers the prose no longer tells."""
    # change "result"; ctrl+s → old paragraph, new answer, state "changed", mark ✎

def test_a_polished_paragraph_edited_in_an_editor_is_the_truth() -> None:
    """Catches a state read from the answers alone: the edit would show as ✨ or be reverted."""
    # state "own", hand_edited True
```

- [ ] **Step 2:** Run the four files → the new tests FAIL.
- [ ] **Step 3:** Implement. `EvidenceTab._template_values` keeps the old paragraph and tags when the drawn story's state is not `own`. A `changed` story shows the note `✎ changed since polish: p to polish again, u to use your own words`.
- [ ] **Step 4:** Those files, then the whole suite → PASS.

### Task 2: The code check

**Files:** Create `compose/verify/figures.py`, `compose/verify/levels.py`, `polish/request.py` (types only), `polish/check.py`; modify `compose/verify/prose.py` (use `figures`; no change in behaviour). Tests: `tests/test_figures.py`, `tests/test_levels.py`, `tests/test_polish_check.py`.

**Interfaces — produces:**
- `figures.unsupported_figures(text, sources: Iterable[str], *, years: bool, spelled: bool) -> tuple[str, ...]`; `figures.unsupported_durations(text, sources) -> tuple[str, ...]` (by span, so "2 years" supports "two years"). `prose.py` calls the first with both flags `False`, and keeps its own duration rule.
- `levels.unsupported_levels(text, sources) -> tuple[str, ...]`, one pattern per claim: senior, led (lead, leading, led; not "led to" / "leading to"), managed, head of, architected, owned, mentored, principal, supervised.
- `PolishRequest(template: StoryTemplate, title: str, answers: dict[str, str], job_title: str | None, declined: tuple[str, ...] = (), failed: tuple[str, ...] = ())` frozen; `.sources() -> tuple[str, ...]` is the title and every answer.
- `check_draft(paragraph: str, request: PolishRequest) -> tuple[Failure, ...]`; `Failure(kind: Literal["number", "tool", "scope", "level"], text: str)`. `job_title` supports level claims only.

- [ ] **Step 1: Failing tests** in `test_polish_check.py`, over one request built from `evidence_fixtures.ANSWERS`:

```python
@pytest.mark.parametrize(("draft", "kind", "text"), [
    ("Cut design time by 50%.", "number", "50"),
    ("Four teams adopted it.", "number", "four"),
    ("Shipped the library in 2024.", "number", "2024"),
    ("Built the library with Kubernetes.", "tool", "kubernetes"),
    ("Built it for enterprise users.", "scope", "enterprise"),
    ("I managed the team.", "level", "managed"),
])
def test_an_invention_fails(draft, kind, text) -> None:
    """Catches a rule left out of the check: the claim would reach a CV with a citation."""

@pytest.mark.parametrize("draft", [
    "I led the rebuild and turned 30 variants into six.",
    "The audit led to one shared set of components.",
    "Built shared components in React and Storybook.",
])
def test_a_faithful_draft_passes(draft) -> None:
    """Catches a check that compares spelling or capitals, or reads "led to" as leading:
    it would reject correct drafts and get switched off."""

def test_a_senior_job_title_supports_senior_and_nothing_else() -> None:
    """Catches the job title joining the sources: a tool or number in a title would count
    as something said about this story."""
```

  Add accents (`Pokédex` / `Pokedex`), `1,200` and `30%` as faithful cases (Review Focus 4).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Spelled numbers are two to ten; "one" is left out because it is mostly a pronoun.
- [ ] **Step 4:** The new files and the existing verifier tests, then the whole suite → PASS.

### Task 3: The polisher

**Files:** Create the rest of `polish/`, `service/polish.py`; modify `config.py`, `service/deps.py`. Tests: `tests/test_polish_request.py`, `tests/test_polish_answers.py`, `tests/test_claude_polisher.py`.

**Interfaces — produces:**
- `schema.PolishedStory(paragraph: str, tags: list[str], questions: list[AskedQuestion])`, `AskedQuestion(field, question, example)`.
- `Polisher.polish(brief: str) -> PolishedStory` (Protocol); `PolishError`; `build_polisher(settings, *, fake, run) -> Polisher`.
- `Question(field: str, label: str, text: str, example: str)`, `Draft(paragraph: str, tags: tuple[str, ...], questions: tuple[Question, ...])`; `brief(request) -> str`; `to_draft(answer: PolishedStory, request) -> Draft`.
- `answers.is_no_answer(text) -> bool`; `answers.merged(answers, field: TemplateField, text) -> dict[str, str]` (new line for prose, `, ` for tags).
- `service.polish_story(request, *, deps) -> tuple[Draft, tuple[Failure, ...]]`.

- [ ] **Step 1: Failing tests**

```python
def test_a_tag_the_owner_never_said_is_dropped() -> None:
    """Catches tags copied from the model: search would match a posting on an invention."""

def test_the_owners_tools_come_first_and_all_stay() -> None:
    """Catches the draft's tags replacing the typed ones, which loses a match silently."""

def test_a_question_for_an_unknown_field_goes_to_the_main_field() -> None:
    """Catches a KeyError, or an answer with nowhere to go, from a field name the model made up."""

def test_questions_past_the_cap_are_cut() -> None:
    """Catches a cap that lives only in the prompt."""

@pytest.mark.parametrize("text", ["I don't know", "not sure.", "No number", "n/a", "  "])
def test_a_non_answer_is_recognised(text) -> None:
    """Catches an exact-match list: a capital or a full stop would put "not sure." into
    the searched paragraph."""

@pytest.mark.parametrize("text", ["not sure of the count, about 40", "none of the teams had one before"])
def test_a_real_answer_that_starts_like_one_is_kept(text) -> None:
    """Catches a prefix match, which would throw away the owner's words."""
```

  `test_claude_polisher.py`, with a stub client: model, system prompt and `output_format` are as set; a provider error and a missing `parsed_output` raise `PolishError`; telemetry holds no story text.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement, after `retrieve/claude.py`. The main field is the template's prose field with the most `lines`. The system prompt says: one paragraph, plain and concrete, past tense, first person implied; only what the answers say; leave out what is unknown; no praise words; ask open questions, never yes/no (a bare "yes" carries no words the check can use); do not ask again about a declined question; each question comes with an example answer. The brief lists each field by key, then declined questions, then what the last draft failed on. `FakePolisher` joins the answers and asks one question about `result`, so its draft always passes.
- [ ] **Step 4:** New files, then the whole suite → PASS.

**GATE 1** — stop. Show the check on good and bad drafts, a story file before and after `accept`, and, with the owner's yes, one real polish of a made-up Dana Levi story (one model call). Raise decisions 1-8.

### Task 4: The polish screen

**Files:** Create `tui/profile/polish_menu.py`, `tui/profile/polish_screen.py`. Test: `tests/test_tui_polish.py`.

**Interfaces — produces:**
- `Accepted(paragraph, tags, answers: dict[str, str])`.
- `PolishScreen(Screen[dict[str, str] | None])(request, *, background: Background, deps: Deps, accept: Callable[[Accepted], str | None])`. `accept` returns why it was refused, or `None`. The screen's result is the answers to put back in the form on `esc`, and `None` after an accept.
- Widget ids: `#p-draft` (TextArea, read-only until `e`), `#p-answer-<i>`, `#p-check`, `#p-status`.

- [ ] **Step 1: Failing pilot tests** with a scripted polisher:
  - opens → one call; the draft, each question with `→ goes into: Result` and its example as placeholder.
  - answer one question, `r` → the second brief holds the answer under `result`; an "I don't know" is in the declined list and in no field; a skipped question is in neither.
  - a draft saying `50%` → `✗ "50" isn't in your words`; `a` does nothing but say so; `e`, remove it → the check runs again on the edit; `a` accepts.
  - an empty draft cannot be accepted (Review Focus 5).
  - `PolishError` → its message in `#p-status`, typed answers still there, `r` calls again (Review Focus 3).
  - `esc` during a call, a second screen opened, then the first answer arrives → the second screen does not change (Review Focus 2).
  - `accept` returns a message → it shows and the draft stays.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Each call carries a new token; the result message is posted to the app and passed on to the screen, which ignores any token but its latest. `r` and `a` are ignored while a call runs, and the status says `polishing…`. With a text box focused, `esc` leaves the box first, as on the profile screen.
- [ ] **Step 4:** Test file, then the whole suite → PASS.

### Task 5: `p` on the evidence tab

**Files:** Create `tui/profile/polish_flow.py`; modify `evidence_pane.py`, `evidence_tab.py`, `evidence_menu.py`, `screen.py`, `tui/app.py`. Test: `tests/test_tui_polish_flow.py`.

**Interfaces:**
- Consumes: `PolishScreen`, `accept`, `own_words`, `write_story`.
- Produces: `polish_flow.request_for(story, entry, pick, profile) -> PolishRequest` (decision 7; the template is the story's, else High-impact work for a job and Side project for a project; `job_title` is the position with the file's company slug, `None` for a project); `EvidenceTab.fill(answers)`; `EvidencePane.polish()`, `EvidencePane.use_own_words()`.

- [ ] **Step 1: Failing pilot tests** with `FakePolisher`:
  - `p`, `a` → the file has the draft, the block and `polished:`; the other stories are byte-equal; the row shows `✨`; `saved, used from the next posting`.
  - `p`, answer, `r`, `esc` → the file is unchanged, the form holds the answer and is dirty.
  - `p` on a hand-written example story, `esc` → file unchanged; `a` → the old paragraph is in the block under `what you did`.
  - `p` on a new, unsaved story, `a` → the story is written to its place; with a blank title, `p` is refused naming Title.
  - `u` on a polished story → the paragraph is the answers again, no `polished:`, mark `✎`.
  - the file is edited while the polish screen is open, `a` → refused, the edit is still in the file, the draft is still on screen (Review Focus 1).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. The purple box sits under the form with v4's text and opens the same flow as `p`. Keys line gains `← u my words  p polish →`. `HELP_EVIDENCE` regains v4's `then p`.
- [ ] **Step 4:** Test file, then the whole suite → PASS. Measure `evidence_pane.py`.

**GATE 2** — stop. Live run on a scratch home with the real model: the owner polishes a story, answers, redrafts, accepts, and tries to get an invention through.

### Task 6: Docs and screenshots

- [ ] **Step 1:** README: `p`, what the check refuses, the model it uses. CLAUDE.md: `polish/`, `stories/polished.py`, `polish_*`, the roadmap line. `scaffold`'s `evidence_guide.md`: the `polished:` line.
- [ ] **Step 2:** `docs/images/build.py` also takes the polish screen, with `--fake`; run it and look at every image.
- [ ] **Step 3:** Whole suite, lint, format, mypy, and the `cv … --fake` render from `workflow.md`; open the PDF.

**GATE 3** — stop. Then commit, push, PR.
