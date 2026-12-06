# Data privacy

The only rule here whose violation cannot be undone. Read it first.

`data/` holds real career evidence and is gitignored. `.gitignore` enforces it:

```
/data/*
!/data/example/
```

- **`data/michael/` holds real contact details and real employment history.** Never commit it,
  never paste it into a document, a commit message, a PR body or an issue, and never send it
  anywhere other than the model call that needs it.
- `data/example/` is fictional, committed and runnable. Every example in a README, a doc, a
  docstring or a test uses it — that is what it is for, and it is why anyone can clone this repo
  and run it.
- Secrets live in `.env`, which is gitignored. Never a default in `config.py`, never a literal
  in a test, never a value in telemetry. `.env.example` carries the variable names so the repo
  is runnable; it must never carry a real value.
- `usage.jsonl` records model, token counts, latency and cost. **Never prompt or response
  text.** The prompts carry the evidence, and the evidence is the private part. This is the one
  claim on this page that `.gitignore` does not enforce for you.
- No test may make a network call. Every external service has a fake, and every client takes an
  injected `client=` so its request shape can be asserted with no key.
