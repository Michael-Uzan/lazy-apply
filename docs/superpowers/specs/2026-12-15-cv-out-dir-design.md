# CV output folder per application — design

Small change. Short design.

## Intent

Every application needs the CV uploaded under the same file name (`<profile name>.pdf`), and
the owner needs to remember later which role each CV was written for. Today `cv` writes one
`cv.pdf` that is renamed by hand and overwritten by the next run.

## Goals

- `lazyapply cv role.txt` writes `out/<company>-<title>/<profile.name>.pdf` and creates the folder.
- The folder is the record of the application: the CV, a verbatim copy of the posting, and a
  small `role.json` (title, company, verdict, plan_key, date).
- `revise` rewrites the PDF in the same folder.

## Non-goals

- No `export` command, no application tracker, no status field.
- No change to the CV store under `.cache/cvs/` — it stays the source of truth for versions.
- `--preview` is unchanged (no role, so `cv.pdf`).

## Approaches

1. No code change: `mkdir` plus `--out "out/acme/Michael Uzan.pdf"` by hand. Works today, but
   typed every run.
2. **Chosen:** `--out-dir` (default `out/`) builds the folder and file name from the role and the
   profile. `--out` still wins when given.
3. `lazyapply export <key>` copying from the store. Cleaner for revisions, but a second step on
   every run.

## Design (my calls, mark any you disagree with)

- `config.py`: `out_dir = REPO_ROOT / "out"`. CLI option `--out-dir` overrides it.
- Folder name: slug of `<company>-<title>`; no company → slug of the role file's stem.
  Lowercase, ASCII, hyphens.
- File name: `profile.name` + `.pdf`, with path separators stripped. Spaces kept.
- Same folder, same posting (matching `role_id` in `role.json`): overwrite. Same folder name but a
  different posting: suffix `-2`, `-3`.
- `--out` given: old behaviour exactly, no folder, no `posting.txt`, no `role.json`.
- `revise <key>`: looks for `role.json` with that `plan_key` under `out_dir`; found → overwrite
  that folder's PDF; not found → `cv.pdf` as today. `--out` still wins.
- Slugging and folder choice are pure functions in `service/` (no printing, no CLI import),
  unit-tested. The CLI only declares options, calls them, writes bytes and echoes the path.
- `.gitignore` gains `/out/`: the PDFs carry real contact details. README and `.claude/` checked
  at commit time; the `cv` examples in README use `data/example` only.
- `role.json` holds no prompt or response text, only the fields above.

## Left to the builder

Exact function names and module split, `role.json` field names, the slug function's handling of
non-Latin characters (fall back to the file stem when the slug is empty).
