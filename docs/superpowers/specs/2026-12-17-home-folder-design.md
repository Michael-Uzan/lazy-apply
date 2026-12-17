# Home folder, init and install — design

Date: 2026-12-17 · Size: project · Step 3 of the local-first roadmap · Status: approved by the owner, 2026-12-17

Decisions marked **(call)** were proposed by the author of this spec and approved with it.

## Intent

Lazy Apply runs only from a clone of its repo, with Docker for Qdrant. After this step, anyone with
Claude Code installs it with one command, runs `lazyapply init`, and works from `~/LazyApply`. The
owner uses the same setup daily, with several profiles: the same person, presented for different
kinds of role.

```
uv tool install "git+https://github.com/Michael-Uzan/lazy-apply#subdirectory=core"
lazyapply init
lazyapply tui
```

## What is true today

Checked on 2026-12-17, by trying each:

- Installing from GitHub with the command above already works, templates included, and the installed
  tool renders the sample CV. On macOS the PDF renderer still needs its Homebrew libraries.
- Every default path hangs off `REPO_ROOT` in `config.py`: `.env`, `data/`, `.cache/`, `out/`, `jobs/`.
  Installed, that resolves inside uv's tool folder, where an upgrade may delete it.
- Qdrant local mode keeps its data, but one process locks the folder: with the TUI open, `lazyapply
  cv` in a second terminal fails. It also returned a score of 1.00000009, which `ScoredEvidence`
  refuses.
- `--in-memory` loads the evidence at start from the embedding cache, so unchanged evidence costs no
  Voyage call. The real profiles hold about 45 blocks each.
- `out/` folders are claimed by posting alone. Two profiles with the same person's name, exporting the
  same posting, write the same PDF path, and the second replaces the first.

## Goals

- Install, `init` and `tui` work with no clone and no Docker.
- Several profiles in one home, with a default and a `--profile` option.
- A newcomer can run the sample before writing any evidence of their own.
- The TUI and a CLI command can run at the same time.
- Answers already paid for stay usable after the owner's data moves.

## Non-goals

- Local embeddings. A Voyage key is still needed for real runs (step 5).
- Turning a CV into evidence (step 5), and the `inbox/` batch run (step 4).
- Switching profile inside a running TUI. Quit and reopen with `--profile`.
- PyPI, Homebrew, Windows.

## Anti-goals

- `init` overwriting anything, ever.
- Real data in the repo, or in uv's tool folder.
- Sample facts ending up in someone's real CV.

## Approaches

**Where evidence is searched**

- **A. In memory by default, Qdrant server optional (call).** Nothing to install or lock, and edited
  evidence counts at the next start with no `ingest` to forget. Every command reloads the profile.
- **B. Qdrant local mode**, as the roadmap said. Its one-process lock breaks the fourth goal, and it
  persists only what the embedding cache already holds.
- **C. Qdrant server required**, as today. Needs Docker, which this step exists to remove.

**How profiles are laid out**

- **A. `profiles/<name>/`, with shared cache and queue (chosen by the owner: several profiles).** One
  home to back up. Cache keys hash content and jobs record their profile, so both can be shared.
- **B. One home per profile.** No new option, but a separate queue, cache and key file for each.

**Running from a clone**

- **A. The home folder everywhere (call).** A clone and an install behave the same, and real data has
  one location. Developers pass `--data-dir ../data/example`, as the README does now.
- **B. Use the repo's folders when inside a clone.** Two sets of rules, and real data stays in the repo.

## Design

### The folder

```
~/LazyApply/
  .env                 VOYAGE_API_KEY and optional settings
  default-profile      one line: the profile used when none is named
  profiles/
    software/          profile.json, evidence/*.md
    mechanical/
    dana-levi/         the fictional sample
  jobs/                the TUI queue, shared; each job names its profile
  out/<profile>/       one folder per application
  .cache/              shared
```

`LAZYAPPLY_HOME` moves it. The folder is created readable by its owner only, because it holds contact
details and a key.

### Choosing a profile

In order: `--data-dir`, `--profile <name>`, `default-profile`, then the only profile if there is just
one. Otherwise the command stops and lists the names. `--profile` and `--data-dir` together are an
error. Every command that takes `--data-dir` today also takes `--profile`.

- `lazyapply profile list` shows the profiles and marks the default.
- `lazyapply profile use <name>` writes `default-profile`. A separate file, so no command ever edits
  the file that holds the key **(call)**.
- A profile's folder name must equal the `profile_id` in its `profile.json`, or loading stops and says
  so **(call)**. Copying a folder is the natural way to start a second profile; with the id left
  unchanged, the two would share one queue. `--data-dir` is exempt.
- `moves` and `revise` take a CV's key, which belongs to one profile. Given a key made for another
  profile, they stop and say so before writing anything. Today a wrong profile is caught only when
  the cited evidence is missing, and `revise --undo` does not check at all. A stored CV's manifest
  gains an optional `profile_id` for this; CVs stored before it have none and are not checked.
- With no home folder, commands stop with "run `lazyapply init` first". `--data-dir` needs no `init`.

### Output

The default becomes `out/<profile_id>/<application>/`, which removes the overwrite described above.
An explicit `--out-dir` is used exactly as given. `cv`, `revise` and the TUI resolve the folder
through one function.

### Search

- `qdrant_url` becomes empty by default. Empty means in memory; a value means that server.
- The in-memory store fills itself from the profile's evidence, in one place. Four commands repeat
  that check today.
- `--in-memory` is removed: it would be the default **(call)**. `docker-compose.yml` and `QdrantStore`
  stay for anyone who sets the URL.
- `ingest` stays. With a server it uploads; without one it fills the embedding cache and reports
  parse errors.
- Both stores clamp a score to 1.0, so rounding cannot fail a search.

### `lazyapply init`

```
$ lazyapply init
Profile name [main]: software
Full name: Dana Levi
Email: dana@example.com
Location: Tel Aviv
Headline: Senior Full-Stack Engineer

created   ~/LazyApply/profiles/software/profile.json
created   ~/LazyApply/profiles/dana-levi/   (a fictional sample to try and copy from)
created   ~/LazyApply/EVIDENCE.md           (how to write evidence)
created   ~/LazyApply/.env                  (add your Voyage key)

ok        claude found
ok        PDF renderer and Arial
missing   VOYAGE_API_KEY: add it to ~/LazyApply/.env

Next: write evidence in profiles/software/evidence/, or try the sample:
  lazyapply tui --profile dana-levi --fake --top-k 5
```

- The new `profile.json` holds only what was typed, with no positions. No placeholder is ever written
  as a fact, and the guide sits outside `evidence/`, where every `.md` file is read as evidence.
- Each prompt has a matching option, so `init` also runs without a terminal.
- Running it again creates only what is missing, then repeats the checks **(call: no separate `doctor`
  command)**. If profiles other than the sample exist, it asks nothing. The first profile created
  becomes the default.
- The checks make no model call. "claude found" means on the PATH; the first real run reports a missing
  login, as it does now.
- The key is never prompted for, so it cannot land in a terminal recording.

### Packaging

- The wheel carries `data/example`. Tried on 2026-12-17: hatch's `force-include` works for an install
  from git and for `uv sync`. It fails for `uv build`, which goes through an sdist; that matters only
  for PyPI, a non-goal.
- In a clone the sample is read from `data/example`. One function knows both places.
- `REPO_ROOT` stays only for the golden set and the tests. Installed, `eval` says it needs a clone.
- `uv tool upgrade lazyapply-core` upgrades. The package keeps its name **(call)**.

### Moving the owner's data

Done by hand at the last gate, with the owner, and not shipped as code: it happens once.

1. **Copy** `data/michael`, `data/michael-mechanical`, `.cache/`, `jobs/` and `out/` into the home. Their
   `profile_id`s already match their folder names. The owner copies `.env` personally.
2. Run one posting already in the cache, and confirm that it makes no Claude call. (Searching still
   embeds the posting's requirements through Voyage, as it does today.)
3. The originals stay until the owner deletes them.

The profiles keep their names. Renaming one changes its `profile_id`, which is part of every CV's key,
so its stored CVs would be composed again. Jobs exported earlier still record the old path; exporting
again updates it.

## Errors

Each is one sentence and exit code 1, never a traceback:

- no home folder, or one that cannot be written
- unknown profile (with the names), or several profiles and no default
- folder name and `profile_id` disagree
- a CV key from another profile
- `--profile` together with `--data-dir`

## Tests

- The suite never touches the real home. A fixture applied to every test points `LAZYAPPLY_HOME` at a
  temporary folder and clears `QDRANT_URL`. This replaces the isolation `--in-memory` gave.
- The order for choosing a profile, each error above, and `init` twice with an edited file in between.
- The same posting exported from two profiles gives two PDFs, and a CV key used with the wrong profile
  changes nothing.
- Evidence edited between two runs is found with no `ingest`.
- At the last gate, by hand: install from the branch into an empty tool folder and home, run `init`,
  and run the sample. Also one CLI run while the TUI is open.

## Documents to update

README (install, quickstart, no Docker), `docs/how-it-works.md` (Qdrant), `CLAUDE.md` (commands,
structure, roadmap), `data-privacy.md` (where real data lives), and `.env.example`, which the owner
edits: agents are denied access to it.

## Gates

1. Home folder, profiles and output paths.
2. In-memory search by default, `--in-memory` removed.
3. `init`, and the sample in the package.
4. Install from the branch, documents, and the owner's data.

## Left to the builder

Module names, the exact wording of messages, how the path settings are derived from the home folder,
and what `EVIDENCE.md` says beyond the format in `docs/how-it-works.md`.
