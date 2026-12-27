# W69 contract (2026-12-27). Base: main 4a51af8. Goal: IFC audit module A+ on everything agents can do.

Rules for every worker:
- Work only in your worktree. Touch only the files you own. If another file must change, say so in the report.
- Never invent norm text, clauses or thresholds. Undecidable = `insufficient_data`.
- Fix bugs test-first. Stage explicit files only. Never push, merge, rebase or `git reset --hard`. Never touch `.codex/`.
- Claude workers commit on their branch. Codex leaves changes uncommitted; the lead commits.
- Report (max 25 lines): commit hash, what changed, checks run with real output lines, what is not done.
- New UI or report strings ship in en, ru and kk.

| Lane | Worktree `../axiom-bim-dev-w69-X` | Owns | Task |
|---|---|---|---|
| crash | crash | src/axiom/jobs/**, src/axiom/clash/**, src/axiom/services/** | Reproduce and fix the job child SIGSEGV (exit -11), see docs/p25/w68-verification.md "App note" |
| backend | backend | src/axiom/api/**, src/axiom/repo/** | Split routes.py (997 lines) with identical OpenAPI; fix order-dependent tests/test_api_concepts.py; verify caps are atomic and quota not double-counted; error message catalogue |
| web | web | apps/web/** except e2e/perf.spec.ts | Job cancel button; 401 form keeps state; component tests; remove unused i18n keys; accessibility pass |
| norms | norms | standards/**, src/axiom/rules/**, docs/p25/norm-*, docs/pilot/onboarding* | Declared label on all declared rules; remaining decidable clauses; clause count fix; verify every KZ rule source exists in the register |
| fix-guide | fixguide | src/axiom/fix_guidance/** (new), its tests | Proposal 1: per rule family, how to fix it in Revit and Archicad (en/ru/kk); pure lookup API; wired into report and UI in wave 2 |
| batch | batch | src/axiom/batch.py (new), src/axiom/cli.py, its tests, docs/batch.md | Proposal 4: headless batch audit of a folder of IFCs, one summary, exit code |
| verify | verify | deploy/**, scripts/**, Dockerfile, docker-compose.yml, src/axiom/backup.py, docs/pilot/runbook.md | Docker + TLS, Postgres migration (0039), restore drill, concurrent upload load test, export/print render check |

Read-only audit lanes (no edits): engine correctness, security. Their findings become wave 2.

Wave 2 (after wave 1 merges): audit findings; fix guidance in report + UI; proposal 2 coverage view; proposal 3 guided fix loop; page performance budgets (idle machine); Playwright e2e, browser walk, full suite, re-grade.

Review: Codex reviews Claude branches, Opus code-reviewer reviews Codex branches. Lead merges one at a time, then runs the tests.
