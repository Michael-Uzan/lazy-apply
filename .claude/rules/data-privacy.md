# Data privacy

The only rule here whose violation cannot be undone. Read it first.

Real career data lives in the home folder, `~/LazyApply`, and never in the repo: evidence, contact
details, pasted postings, finished CVs and the key. Anything else under `data/` is a leftover, and
`.gitignore` still keeps it out:

```
/data/*
!/data/example/
```

- **Every profile in `~/LazyApply/profiles/` but `dana-levi`, and `data/michael*`, holds real contact
  details and real employment history.** Never commit it,
  never paste it into a document, a commit message, a PR body or an issue, and never send it
  anywhere other than the model call that needs it.
- Finished CVs go to the output folder the owner chose on the settings screen. By default that is
  `~/LazyApply/out`; moved elsewhere, it may be synced or readable by other accounts, and the
  screen says so. Never point a test or a demo at it: tests run in a temporary home.
- `data/example/` is fictional, committed and runnable. Every example in a README, a doc, a
  docstring or a test uses it — that is what it is for, and it is why anyone can clone this repo
  and run it.
- Secrets live in `~/LazyApply/.env`, which only its owner can read. `.env` is gitignored too. Never a default in `config.py`, never a literal
  in a test, never a value in telemetry. `.env.example` carries the variable names so the repo
  is runnable; it must never carry a real value.
- `usage.jsonl` records model, token counts, latency and cost. **Never prompt or response
  text.** The prompts carry the evidence, and the evidence is the private part. This is the one
  claim on this page that `.gitignore` does not enforce for you.
- No test or demo may touch the real home: `conftest.py` points `LAZYAPPLY_HOME` at a temporary
  folder for every test, and a manual run sets it to a scratch one.
- No test may make a network call. Every external service has a fake, and every client takes an
  injected `client=` so its request shape can be asserted with no key.
