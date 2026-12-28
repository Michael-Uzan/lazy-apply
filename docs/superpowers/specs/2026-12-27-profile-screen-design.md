# Profile screen — design

Date: 2026-12-27 · Size: project, four slices · Status: approved by the owner, 2026-12-27

Decisions marked **(call)** were proposed by the author of this spec. Everything else was decided by the
owner in the brainstorm. The approved look is mockup v4:
`.superpowers/brainstorm/2040-1798386721/content/profile-screen-v4.html`.

## Intent

Today a profile is two kinds of file, edited by hand: `profile.json` (the hard facts) and
`evidence/*.md` (the stories). Getting them right means reading `EVIDENCE.md` and knowing the format.
The owner wants to fill both from the TUI, with guidance good enough for someone who has never seen
the format, and the owner will test that by deleting their own profile and starting again from nothing.

Evidence decides everything downstream: the fit verdict, its citations and every CV bullet. A thin
or vague story costs matches and makes weak bullets. So the evidence tab gives each story guided
fields, and offers an AI **polish** that turns plain notes into clear, concrete prose. Polish asks
about what is vague, and code rejects any draft that says something the user did not.

## What is true today

Checked on 2026-12-27 against `main` (`1a1527e`).

- `Profile` (`domain/profile.py`) holds name, headline, location, email, phone, links, education
  (degree, institution, graduated, url), positions (company, title, start, end, url), stack,
  looking_for (title, years) and hobbies. Frozen pydantic. `load_profile` validates and names the bad
  field. Nothing writes `profile.json` but `init`.
- `location` is required, but the CV never prints it (`compose/render/assemble.py` says why). It is
  injected into the matching prompt, where it answers relocation and work-permit lines.
  `cli/init.py`'s `--location` help says "Printed on the CV", which is wrong.
- `links` has no cap. All of them print in the CV header after email and phone (`assemble.py`
  `contact_items`), label as text and URL as target.
- Looking-for years are declared by the user, not computed (`compose/experience.py` says why).
- Evidence: one `.md` per job (front matter: company, role, start, end) or project (`kind: project`,
  name, optional year, tagline, links). Each `##` heading is one story, with a `tags: [...]` line,
  then prose (`ingest/parser.py`, 216 lines: over the size ceiling and flagged "split before adding").
- The in-memory store rebuilds from files on each run (`open_store`), so a saved story is searched
  from the next posting on. Qdrant users run `lazyapply ingest`.
- The CV checks already in `compose/verify/` read prose against sources: `prose.py` (numbers),
  `terms.py` (`unclaimed_terms`), `claims.py` (`unsupported_claims`: production, enterprise, at
  scale…). None covers level words ("senior", "led", "managed").
- `tui/opener.py` opens a file in the user's editor (`open` on macOS, `xdg-open` on Linux).
- Dashboard keys in use: j k n l e t r D p s q.

## Goals

1. Fill and change every hard fact and every story from the TUI, with no knowledge of the format.
2. **The files are the truth.** The screen holds no copy: it reads files when opened and writes them on
   save. A change in an editor shows on the screen next time it is opened, and a change on the screen is
   in the file.
3. Guidance on every field: a placeholder with an example, a hint, and a help panel saying what the
   section is for, how to fill it in and what matters.
4. Polish turns a story's notes into prose that matches and composes better, and cannot add a fact.
5. Templates for any field, not only software: a nurse, a recruiter, a volunteer and a student each find
   their shape. Users add their own.

## Non-goals

- Onboarding from an uploaded CV. That comes after this, and reuses polish.
- Model choice and token usage in the TUI. That is a separate brainstorm.
- Switching profile inside the TUI.
- Any AI on the hard-facts tab.

## Anti-goals

These would make it a failure even if it worked:

- **A polished story that claims something the user did not say:** a number, a tool, "senior", "led",
  "production". A bullet cites the story, so the invention would reach a CV with a citation behind it.
- A second copy of the data that can disagree with the files.
- Saving a file that `load_profile` or the parser would then reject. A save either produces a valid
  file or does not happen, and the message names the field.
- A stack that becomes a keyword list. The screen says plainly that each item may be asked about in an
  interview.

## The screen

Shown in mockup v4. One screen, two tabs.

- Dashboard: **`f`** opens the hard-facts tab and **`v`** opens the evidence tab **(call: keys)**.
  Inside, `1` and `2` switch tabs and `esc` goes back. A profile with no evidence and no positions
  opens on this screen, at hard facts, instead of the dashboard **(call)**.
- **`o`** opens the file behind the current view in the user's editor: `profile.json`, the story's
  `.md`, or the templates folder. On return the screen rereads the file. A file broken by hand shows the
  parser's error and the line, not a form.
- Every field has a grey example placeholder and a hint. There is a help panel on the right of each tab
  (texts as in v4).

### Hard-facts tab

- An amber banner: **"🔒 NO AI ON THIS TAB.** This is your CV's skeleton. Everything here goes onto the
  CV exactly as you type it."
- Sections: Contact, Positions, Education, Stack, Looking for, Links, Hobbies. There is a side list to
  jump between them, and positions, degrees, roles and links can be added and deleted.
- Education gains an optional **Honours / grade**, printed after the degree ("B.Sc. Computer Science,
  cum laude"). Hint: only what is on the diploma or transcript.
- Stack has a red box: "⚠ Only tools you really know. Each one is on every CV, and an interviewer may
  ask about any of them. Not a keyword list. Missing one a posting wants? Add the story where you used
  it, not the word."
- Links say they print in the CV header, with a small header preview and an "n of 5" counter.
- Location says it is not printed and is only used for relocation and permit lines. It becomes
  optional.
- Saving validates through `Profile` before writing. One atomic write (`atomic.py`).

### Evidence tab

- A side list of stories, grouped by job, project and beyond-work, each marked ✨ polished or ✎ own
  words only. Positions in hard facts with no evidence file get a warning.
- A story opens in its template's fields, as multi-line text areas. "What you did" is the largest.
- Under the form is a purple box: **"✨ Polish with AI: recommended (p)"**, with a line on why.
- `a` opens the template picker, `D` deletes a story (with a confirm), and `ctrl+s` saves.
- A story with no "your words" block (written by hand) opens as a single text box with its title and
  tags, and saves back the same way.

### Polish (`p`)

1. The model gets the story's fields and returns a draft paragraph, its tags, and up to N questions
   about what is vague **(call: N in config, 3 to start)**. Each question names the field its answer
   belongs in.
2. The screen shows your words, the draft, and each question with its own answer box. The box's
   placeholder is an example answer, and "I don't know" is a fine answer.
3. `r` writes the answers into their fields and redrafts. Skipped questions stay open, and no new
   ones are asked: they come once, with the first draft (owner, gate 2). Rounds are unlimited.
4. The **code check** runs on every draft against the story's fields (the user's words only, never the
   posting or other stories):
   - numbers: reuse the rule in `prose.py`;
   - tools: `unclaimed_terms`;
   - scope claims: `unsupported_claims`;
   - level claims: a new closed list (senior, lead/led, managed, head of, architected, owned, mentored…)
     **(call: new module beside `claims.py`, the same shape)**. "Senior" is also supported by the job's
     title in `profile.json`.
   A failing draft cannot be accepted. It shows what failed, and can be redrafted or edited by hand.
   An edit by hand is checked again.
5. `a` accepts the draft into the story, `e` edits it, and `esc` keeps your words with no polish.

Polish runs on the model backend in use (`build_client`) on a background thread, as the reviser does.
`--fake` has a fake polisher. Telemetry records it like every other call. Its prompt lives in a
`prompts.py`, with no numbers in it.

## Storage — approach A (chosen)

A story's raw answers live in the same `.md`, under the story, in a comment block that search skips:

```markdown
## Design-system rebuild
tags: [react, css, figma, storybook]

Audited the product's UI and found around 30 button variants…

<!-- your words
template: high-impact-work
problem: every team built its own buttons…
what you did: …
role: my idea, i led it, 2 other devs helped
result: 30 variants → 6, used by 4 teams
-->
```

- The paragraph is what is embedded, searched and cited. The block is never embedded.
- Multi-line answers need a format that survives an editor; the exact encoding is left to the builder,
  provided a hand edit to one answer does not break the others.
- A story with no block is valid, and is how every story is today.
- **Before polish (call):** the paragraph is the fields joined in template order, without labels:
  the user's own words, so nothing to check. It is searched from its first save.
- **Polished or not (call):** the block stores a hash of the fields and of the paragraph as they were
  when a draft was accepted. ✨ means both still match. A field changed since then shows "✎ changed
  since polish" and keeps the old paragraph until the user re-polishes or chooses "use my words".
  A paragraph changed in an editor is the truth: it shows ✎, never reverted.
- **Polish on a hand-written story (call):** allowed. `p` first moves the whole paragraph into "What
  you did" and creates the block, so the check has words to compare against. The draft's tags go
  through the same checks as its prose.
- Rejected: **B**, a notes file beside the `.md` (two files drift; renaming a story in an editor
  orphans its notes), and **C**, keeping only the polished text (no re-polish, and the check has no
  words to compare against).

## Positions and evidence stay in step (owner: 1a)

Evidence files repeat company, role and dates in front matter, and stories join a position only by
`slugify(company)` (`plan.py`, `cutoff.py`, `verify/facts.py`). So:

- Changing a position's company, title or dates on the hard-facts tab rewrites the front matter of its
  evidence file in the same save, and renames the file when the company slug changes. Both writes
  succeed or neither is kept.
- Deleting a position that has stories asks: delete its stories too, or keep them (they then show a
  warning: no matching position).
- A new job story created from the evidence tab picks its position from hard facts, so its front
  matter is copied, never typed twice.

## Changes reach the running TUI (owner: 2b)

Today `cli/tui.py` loads and embeds evidence once per run into a frozen `Session`. From slice 2:

- A save on either tab reloads the profile and the evidence, and re-embeds only stories whose text
  changed (the embedding cache makes the rest free).
- The queue takes the new data between postings. A posting already running finishes on the data it
  started with. The swap follows `retuned`: a new `Session` handed over, nothing mutated.
- Slice 1 alone says "saved, used from the next launch". Slice 2 replaces that.

## Templates

- A template is a `.md` file: a name, a group, the evidence kind it writes (job or project), and its
  fields, each with a label, a hint, an example placeholder and a size. Built-ins ship in the wheel.
  The user's own go in `~/LazyApply/templates/` and are listed under "Yours" **(call: format and
  folder)**.
- The built-in set is the 20 in v4, in four groups: At work, Leading people, Beyond work, Learning &
  recognition.
- **Open, decided in slice 4:** volunteering, military service, courses, awards and career breaks are
  neither a job nor a project. Either the evidence format gains kinds, and the CV a section for them,
  or each template writes a job or a project. Slices 1-3 ship only templates that are already a job or
  a project.

## Slices

Each slice is its own plan and its own gate. Stop at each one.

1. **Hard-facts tab.** Screen frame, `f`/`v`/`1`/`2`/`o`, the whole hard-facts form, and the schema
   changes: honours (and its line in `cv.html.j2`, which bumps `TEMPLATE_VERSION`), location
   optional, the link cap (a `config.py` knob, 5 until a render is measured, enforced in `Profile` so
   a hand edit is caught too; a file over the cap fails to load with a message naming `links` and the
   cap, the way every other bad field does **(call)**), and the `init --help` fix. The TUI must also
   start with no evidence at all (`load_evidence_dir` raises on an empty folder today), so a new user
   lands on this screen.
2. **Evidence tab, no AI.** Split `ingest/parser.py` first. Then the "your words" block (parse, skip
   when embedding, write back), the story list, built-in job and project templates, save, delete,
   positions and evidence kept in step, and the live reload.
3. **Polish.** Polisher protocol with real and fake implementations, the prompt, the level-claim
   check, the question-and-answer loop, accept/edit/redraft.
4. **Templates.** The user templates folder, the remaining built-ins, and the evidence-kinds decision.

## Left to the builder

The widgets, the layout of the files under `tui/` (a `profile/` package like `review/`), the
answer-block encoding within the rules above, how a write keeps an editor's formatting of untouched
stories, and the text of the hints beyond what v4 shows.
