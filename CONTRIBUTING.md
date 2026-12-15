# Contributing

Thanks for helping. Axiom checks building models, so correctness and honest verdicts matter more than speed.

## Set up

```bash
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pytest -q
cd apps/web && npm ci && npm run typecheck && npm test
```

## Rules of the road

- Open an issue before a large change. Small fixes can go straight to a pull request.
- Every new rule or bug fix comes with a test. Bug fixes start with a failing regression test.
- A rule returns `pass`, `fail`, `not_applicable` or `insufficient_data`. Missing data is never a guess.
- Norm-register changes (`standards/kz/norm-register.yaml`) need the clause quote and the document edition. Do not paste licensed norm text beyond a short quote.
- Do not commit IFC models you do not have the right to share. Record source and licence in `examples/models/SOURCES.md`.
- By contributing you agree your work is licensed under Apache-2.0.
