# W68 Wave A contract (2026-12-24). Base: main 1a5ad5a. Source: docs/p25/w67-backlog.md section A.
Rules: nobody verifies own work; never invent norm text; undecidable = insufficient_data; stage explicit files only; never push; never touch .codex/; commit on your branch, report hash + checks run + limits.
| Worker | Branch / worktree (../axiom-bim-dev-w68-X) | Owns (only these) | Task (backlog ids) |
|---|---|---|---|
| Sonnet | claude-report | src/axiom/report/*, src/axiom/findings.py, src/axiom/api/schemas.py (FindingOut only), apps/web/**, tests for these | A1: typed basis + declared chip, H4 report line, H7 submission ru, CSV/XLSX RU headers, CSV quirks, repro table keys, run_header tz, 401 form state, unused i18n keys |
| Codex | codex-backend | src/axiom/jobs/**, src/axiom/repo/** (+migration 0039), src/axiom/api/app.py, auth.py, team.py, config.py, tests/ for these | A2: atomic caps, cancel endpoint, fair queue, interrupted blob cleanup, download audit + hash chain, spool dir + disk check, expires_at backfill, typed handlers, Literal types, pagination, UTC dates. NOT routes.py split (deferred), NOT schemas.py |
| Sonnet | claude-norms | standards/**, src/axiom/rules/**, kz_norms, docs/p25/norm-*, onboarding docs, README count text | A3: all norm items in backlog A3 |
| Antigravity | agy-verify | .github/workflows/**, apps/web/e2e + playwright.config.ts, docs/p25/w68-verification.md | A4: Playwright e2e, npm build, landing build, CI e2e/done-gate/perf smoke; report failures, do not fix files owned by others |
Reviewer is never the implementer: Codex reviews Sonnet branches, Opus code-reviewer reviews Codex branch. Lead merges one at a time.
