# TUI settings screen — design

Date: 2026-12-17 · Size: project · Local-first roadmap, between steps 3 and 4 · Status: approved by the owner, 2026-12-17

Decisions marked **(call)** were proposed by the author of this spec and approved with it. The owner decided that there is
one shared config for all profiles.

## Intent

The owner uses the tool daily and should not edit code or a dotfile to tune it. Pressing `s` on the
dashboard opens a screen that shows each setting, what it does and what it is set to, and changes it on
the spot. One set of values serves every profile, and the CLI reads the same ones.

## What is true today

Checked on 2026-12-17 against `main` (PR #49 merged).

- The output folder and the fit thresholds are `Settings` fields, so `.env` reaches them. Years back, max
  jobs, minimum projects and max revisions are constants in `config.py`: changing one means editing code.
  Deep mode as the default is written into the paste box.
- An `OUT_DIR=~/Documents/CVs` in `.env` is not expanded. It would create a folder named `~`.
- A bad value in `.env` is a traceback in every command but `init`.
- A posting that does not fit is final. `jobs/states.py` says why: running it again "would say the same
  thing". That stops being true once the thresholds can change.
- `eval` judges the golden set with the thresholds from `Settings`, so a personal value would change
  the measured results.
- Claude's judgments are cached and the verdict is computed from them in code, so a new threshold needs
  no new judgment.

**Measured: how many projects the page can be made to carry.** Rendered offline with the fake composer,
long fictional bullets and eight spare projects, on a posting that matches well and one that does not:

| Minimum projects | 4 jobs | 7 jobs |
|---|---|---|
| 2 (today) | fits, nothing trimmed | fits, nothing trimmed |
| 3 | fits, nothing trimmed | fits after up to 3 trims; one posting kept only 2 projects |
| 4 | fits after up to 1 trim | fits after up to 5 trims, the limit; both kept only 2 projects |
| 5 | fits after up to 4 trims | **fails: two pages, no CV** |

## Goals

- Change a setting in the TUI and have the next posting use it, with no restart.
- The TUI and the CLI always agree on a value.
- No value the screen accepts can stop CVs from being made.
- The screen says what a change costs or affects before it is made.

## Non-goals

- Settings per profile.
- A CLI command for settings. The file is plain JSON and can be edited by hand.
- The input folder. It joins with step 4 (inbox), as one more row.
- Switching profile inside the TUI.

## Anti-goals

- Any command writing `.env`, the file that holds the key.
- A key shown on the screen, or stored in the settings file.
- A setting that looks changed but has no effect.

## Approaches

**Where values are saved**

- **A. `~/LazyApply/settings.json` (chosen).** Written only by the app, holding only what was
  changed. The key's file is never touched.
- **B. Write into `.env`.** One file instead of two, but a bug in our rewriting could lose the key or the
  user's comments.
- **C. TOML.** Nicer to edit by hand, but Python reads it and cannot write it, so it needs a dependency.

**Which value wins when several places set one**

- **A. Command option, environment variable, `settings.json`, `.env`, default (chosen).** What is
  saved on the screen takes effect even if `.env` has an older value. An environment variable still
  overrides for one run.
- **B. `.env` above `settings.json`.** Every row would need a "`.env` overrides this" state, and the
  owner would be sent back to the dotfile this screen replaces.

**When a change takes effect**

- **A. From the next posting (chosen).** The running posting finishes with the values it started
  with. It means the app must replace the settings it holds while the queue runs.
- **B. After a restart.** Less code, but a change that seems to do nothing is the third anti-goal.

## Design

### The settings

| Setting | Default | Accepts | Help line |
|---|---|---|---|
| Output folder | `~/LazyApply/out` | absolute path or `~/…` | Where finished CVs go. Earlier ones stay where they are. |
| New postings open as | deep | deep, quick | Deep waits for your review. Quick writes the PDF at once. |
| Years back | 15 | 1–50 | Jobs that ended longer ago are left off. |
| Max jobs | 7 | 1–7 | Only the newest are kept. Seven is the most that fits one page. |
| Minimum projects | 2 | 0–3 | Tried for even if the posting asks for none. A full page may show fewer. |
| Revisions per CV | 20 | 1–100 | After this many, generate the CV again. |
| Must-haves for a CV | 80% | 0–100% | How many of the posting's must-haves your evidence must meet. A partial match counts half, so 4 full and 1 partial of 5 is 90%. The score below must pass too. |
| and score for a CV | 70 | 0–100 | A 0–100 total: must-haves count 80, nice-to-haves 20. Example: 80% of must-haves gives 64, so 70 needs 30% of the nice-to-haves. |
| Must-haves for borderline | 60% | 0–100% | Short of a CV but at least this: "borderline". Below it: "doesn't fit". Neither gets a CV. |

The screen also shows common values, so nobody has to guess what a number means (asked for by the owner).
They are suggestions, not measurements:

| Setting | Common values |
|---|---|
| Output folder | `~/LazyApply/out`, `~/Documents/CVs` |
| New postings open as | deep for jobs you care about · quick for many at once |
| Years back | 10 focused · 15 normal · 20+ long career |
| Max jobs | 4–5 more lines per job · 7 full history |
| Minimum projects | 0–1 experience first · 2 normal · 3 few jobs, strong projects |
| Revisions per CV | 10–20 is plenty |
| Must-haves for a CV | 70% more CVs · 80% normal · 90% strong fits only |
| and score for a CV | 60 nice-to-haves barely count · 70 normal · 80 picky |
| Must-haves for borderline | 50–60%, never above "Must-haves for a CV" |

- **Minimum projects stops at 3 (call)**, from the table above: 4 uses every trim on a seven-job CV and 5
  fails. Zero does not mean no projects, because spare room on the page is still filled with them.
- "Must-haves for borderline" only changes what a refusal is called. It is offered because "Must-haves for a CV" has no
  effect below it, so the screen refuses that combination and says so.
- The file keeps coverage as `0.8`, as `Thresholds` does. Only the screen shows a percentage.
- **Not offered (call):** the keys; the model names, backend, Qdrant address and timeouts, which stay in
  `.env`; total bullets, matched projects and top-k, which were measured and not chosen by taste.

### Choosing the output folder

On macOS, `enter` on the row opens Finder's "Choose folder" window (`osascript`). Cancel opens the field,
for a typed or dragged path. Elsewhere `enter` opens the field. Asked for by the owner at gate 3, over a
folder tree inside the screen or completion of a typed path.

### The screen

```
 settings · shared by all profiles

   Output folder               ~/Documents/CVs             changed
   New postings open as        deep
 ▸ Years back                  10                          changed
   Max jobs                    7
   Minimum projects            2
   Revisions per CV            20

   Must-haves for a CV         80%
     and score for a CV        70
   Must-haves for borderline   60%

 Jobs that ended longer ago are left off. 1 to 50, default 15.
 Common: 10 focused · 15 normal · 20+ long career
 The next CV for a posting may be written again, which uses your Claude subscription.

 enter change   d back to default   esc close
```

- `enter` edits the value in place, and `enter` again checks and saves it. `esc` cancels the edit. On the
  mode row, `enter` switches between the two.
- A refused value stays in the field, with the reason in one sentence, and nothing is saved.
- `d` removes the value from the file, so the row goes back to `.env` or the default.
- A row set by an environment variable is marked "set by `MAX_JOBS`" (its real name) and refuses edits,
  because saving would have no effect. A row whose value comes from `.env` is marked ".env".
- The line about writing a CV again appears on years back, max jobs and minimum projects. A CV is written again only if
  its plan really changes; otherwise the stored one is reused, as today.
- For an output folder outside the home, the help line adds that the folder may be synced or readable by
  other accounts. The home is private and another folder may not be.

### The file

```json
{
  "max_years_back": 10,
  "out_dir": "~/Documents/CVs",
  "thresholds": {"generate_at": 0.75}
}
```

- Keys are the names of `Settings` fields. The four constants and the default mode become fields, with
  their docstrings. Ranges live on the fields, so the screen, the file and `.env` are held to the same ones.
- Only changed values are stored, so a better default in a later version still reaches everyone.
- Thresholds merge one by one across sources. Tried with pydantic-settings: `min_score` from `.env` and
  `generate_at` from the saved values both applied.
- A key the screen does not offer is an error naming the key. That covers typing mistakes, and an API key
  pasted into the wrong file. The message never shows a value.
- Saving rereads the file, changes one key, checks the whole result, and replaces the file in one step
  (`atomic.py`), so two open TUIs do not undo each other's earlier changes.
- The output folder has `~` expanded, from any source. A relative path is refused, because it would depend
  on where the command was started. So is a path that is a file, or that cannot be created. The folder
  itself is created by the first export.

### Where the values go

- The four limits travel as one frozen object inside `Deps`, beside the thresholds. `plan_cv`,
  `generate_cv` and `revise_cv` read it from there, so `plan` and `cv` cannot compute different keys for
  one posting.
- The limits are not added to `plan_key`. The key already covers the jobs and projects on the plan, so a
  change that alters nothing still reuses the stored CV.
- `lazyapply plan` prints the reason a job was cut using the current values. Today that text is built from
  the constants at import.
- `eval` ignores `settings.json` **(call)**: it measures the shipped defaults, so the numbers stay comparable.

### Changes while the app runs

- Each posting takes one snapshot of the settings when it starts, as does each revision and each export.
  Waiting postings use the values in force when their turn comes.
- New values must not reload evidence or embed anything: only the thresholds, the limits and the output
  folder are replaced. `--data-dir`, `--cache-dir` and `--top-k` given at start keep applying.
- The default mode sets how the paste box opens. Postings already in the queue keep their mode.
- Changing the output folder moves nothing. Rows keep the path they were exported to, and `o` and `f` still
  open it. Exporting again writes to the new folder. `lazyapply revise` looks only in the current folder, so
  an earlier CV needs `--out-dir`; without it the PDF goes to `cv.pdf` in the working directory, as today.

### Trying a posting again

`r` also works on a posting that did not fit, borderline included **(call)**. It goes back in the queue and
is judged with the current thresholds. Without this, lowering a threshold could not help the posting that
prompted it, short of pasting it again. The cached judgments are reused, so the fit check calls Voyage but
not Claude. If the posting now fits, writing its CV does use Claude.

## Errors

Each is one sentence and exit code 1, never a traceback, in every command:

- `settings.json` is not valid JSON, has an unknown key, or has a value out of range: the file, the
  setting and what is accepted.
- The same for a bad value in `.env` or the environment.
- The file cannot be written: shown on the screen, and the old value stays in force.

A broken file also stops the TUI from opening, so the message says to fix or delete the file.

## Tests

- Which source wins, for each pair, and thresholds merged from two sources.
- Every range at both ends, "write from" below "borderline from", and each refused output folder.
- A refused value, or a failed write, leaves the file byte for byte as it was. `.env` is never written.
- Each setting changes what it names through the real path: a job cut, a project added, a revision
  refused, a verdict changed, a PDF in the new folder, the paste box's mode.
- `plan` and `cv` print the same key with non-default limits.
- A change made while a posting runs does not affect it, and does affect the next one.
- Changing a limit that cuts nothing reuses the stored CV, with no composer call.
- `eval` gives the same result with a `settings.json` present.
- Three projects on a seven-job CV still render to one page, so the measured limit is held by a test.

## Documents to update

README (the `s` key, the dashboard screenshot), `docs/how-it-works.md` (the home folder and which value
wins), `CLAUDE.md` (structure, roadmap), and `data-privacy.md`: finished CVs may now live outside the home.

## Gates

1. **The file.** The new fields, `settings.json` read by every command, errors in one sentence. Shown by
   editing the file by hand and running `plan`.
2. **The screen.** `s`, edit, reset, refusals, sources.
3. **In the running app.** Changes reaching the queue, `r` on a posting that did not fit, documents.

## Left to the builder

Module and class names, the Textual widgets, exact wording, how the app hands new settings to the queue, and
how a row finds out which source set it.
