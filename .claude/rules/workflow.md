# Workflow

## Branches

- **Never commit or push to `main`.** Every change lives on a branch cut from `origin/main`.
- Names: `feat/<topic>`, `fix/<topic>`, `chore/<topic>`, `refactor/<topic>`, `docs/<topic>`.
  kebab-case, short.
- Breaking change: same prefix plus `!` in the commit and PR title (`feat!: …`).

## Process

1. When asked to build something: say what you will do, get a yes, then create the branch.
2. Non-trivial work: a spec in `docs/superpowers/specs/`, a plan in `docs/superpowers/plans/`.
3. Write the failing test first for pure logic. Run it. Watch it fail for the *right* reason —
   a test that fails on a typo has proved nothing.
4. Before asking to commit, from `core/`:
   `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
   Anything that touches the rendered CV: also
   `uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --top-k 5
   --data-dir ../data/example --out /tmp/check.pdf`, and open it.
5. **Show the result first and wait for approval.** Never commit or push before the owner has
   seen it. Iterate locally so there are no "add X, revert X" pairs in the history.
6. **Stage explicitly, file by file. Never `git add -A` or `git add .`** — the owner edits
   configuration in parallel, and staging everything commits his work by accident.
7. Before committing: check the diff against `README.md`, `CLAUDE.md` and `.claude/rules/`.
   A change to a screen, a key or the sample retakes the README screenshots
   (`docs/images/build.py`, see [README](readme.md)); the owner should never have to ask.
   Update what the change made wrong, delete what is stale, and add a rule only if it would have
   prevented a real mistake in this PR. Most changes need no README edit; check every time.
8. After approval: commit (Conventional Commits), push, open the PR.
9. **Never merge.** The owner merges.

## Review gates

This project is built slowly on purpose. It is a portfolio piece, and the owner intends to
understand every line of it. At each gate in a plan: stop, explain what was written and why,
show it running, and wait for the word. Do not start the next slice on your own initiative, and
do not batch two gates into one.

## Pull requests

```bash
git push -u origin <branch>
gh pr create --base main --title "<type>: <summary>" --body "<body>"
```

- Title: Conventional Commit style.
- Body: one to three short bullets on what changed, a `README:` line and a `.claude:` line (what
  changed there, or "no changes needed"), then one `Verified:` line naming the checks that ran. No essays, no
  template headings.

## Do

- Put every tunable number in `config.py`, or in a module constant with a docstring saying why
  that value.
- Delete unused code, fields and exports rather than keeping them "for later".
- Record a deviation from the plan in the commit message, and raise it at the gate.

## Don't

- Don't add a dependency without a reason in the PR description.
- Don't put a number inside a prompt string. A number in a prompt cannot be unit-tested, swept
  against the golden set, or explained to a user.
- Don't verify what you can make impossible. If the schema can simply have no field for the
  thing, that beats checking it afterwards — this is why no CV hallucination can invent a
  degree.
- Don't add a check that fires on correct content. A check that cries wolf gets switched off,
  and then it is worse than nothing.
