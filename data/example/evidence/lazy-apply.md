---
kind: project
name: Lazy Apply
year: 2026
tagline: grounded RAG fit engine
ai: llm
links:
  Code: https://github.com/example/lazy-apply
  App: https://lazy-apply.example.app
---

## Grounded RAG fit engine
tags: [rag, python, qdrant, embeddings, evals]

Built a retrieval pipeline that decides whether a candidate fits a job posting
and cites the evidence behind every judgment. Hard facts are injected verbatim
and never pass through retrieval; the model emits only a per-requirement status,
and a pure function owns the verdict. Measured recall@3 of 0.955 and MRR of
1.000 against a hand-labelled golden set of 21 requirements.

## Offline-testable AI architecture
tags: [python, pytest, protocols, testing]

Put protocol seams behind every external service - embedder, vector store,
extractor, evaluator - each with an offline fake. The whole suite runs in under
two seconds with no API key and no database, which is what made it practical to
unit-test the parts that decide a user-visible outcome.
