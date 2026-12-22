# W67 plan: IFC auditing module to A / A+ (drafted 2026-12-22)

Grades are the lead's own assessment on 2026-12-22 (AI review, not an independent audit). Status: PLAN, nothing here is done unless marked.
Rule: nobody verifies their own work; undecidable norm items stay `insufficient_data`; never invent norm text.

## Grade targets

| Area | Now | A needs | A+ needs |
|---|---|---|---|
| Engine (parse, bSI, IDS, clash, gate) | B+ | upstream bSI parity verified; Postgres + Docker/TLS run; perf run on 73 MB hospital IFC | 20+ real-model corpus green in CI; load test with N concurrent uploads |
| KZ norms | C+ | G-10 specialist sign-off on declared rules; missing register texts (СП РК 2.02-101-2022, 3.02-111-2012); per-row basis field | all 248 checkable clauses decided or explicitly `insufficient_data` with reviewed "Decidable after"; native-reviewed ru/kk |
| Beam check | C | real СП РК EN 1990/1993 texts in repo; named engineer review; limits from source not placeholder; SLS/ULS separated | continuous/cantilever, rolled sections, IFC material psets, engineer benchmark set |
| Trust and wording | B- | usability session with 2-3 non-technical officials; native KK review | pilot institute runs it unmoderated once without support calls |
| Pilot ops | B- | atomic caps (DB-level), cancel endpoint, fair queue, audit log incl. downloads, multipart off /tmp, support contact + retention decided | pentest, backups drill on pilot host, monitoring/alerts |
| Reports/exports | B | print preview and Excel opened by a human; RU headers in CSV/XLSX; H4 advisory line in report | digital signature (ЭЦП) integration decision |
| Test evidence | B | Playwright e2e green on merged main; landing build; browser walk | CI runs e2e + perf smoke on every push |

## Workstreams (agent-doable now, in order)
1. Basis field: typed `basis` on FindingOut + per-row "declared" chip (web, report); migration if stored.
2. Backend hardening: DB-level caps (atomic), cancel endpoint, round-robin queue, audit log for downloads, multipart spool dir, blob cleanup for interrupted jobs, FK indexes (migration 0039), UTC dates, Literal types, pagination, typed error handlers, routes.py split.
3. Norm gaps: remaining clauses from `docs/p25/w66-skipped.md` that need only supplied inputs; document new inputs (FireCompartmentCount, UndergroundStoreyCount, LiftUse) in norm-audit + onboarding; second AI review of declared rules.
4. Beam: engine refactor for SLS/ULS split, continuous spans; stays "Not for design" until engineer sign-off.
5. Verification runs: Playwright e2e, landing build, browser walk (Playwright MCP), Docker compose + TLS locally, Postgres migration run, perf run, Excel/print via headless render.
6. Report polish: RU/KK CSV/XLSX headers, repro table labels, H4 in report, H7 submission.py ru default.
7. CI: e2e + public-claims + done-gate in CI.

## Owner-blocked (agents cannot close)
G-10 KZ specialist sign-off; G-11 checklist; register texts for 2.02-101-2022 and 3.02-111-2012; Kazakh native review; named engineer + СП РК EN 1990/1993 texts; pilot institute; named support contact; retention period + hosting location; ЭЦП, pentest; public release OK; exact Opus/Sonnet 5.6 model IDs; real Revit/Archicad BCF round trip; JDK for COBie validator.

## Roadmap items not started (after IFC module reaches A)
CAD-to-BIM; agentic building. Per user: only after the IFC module is complete.

## Order of work
Wave A (parallel, disjoint files): 1+6 (report/web), 2 (backend), 3 (norms, sole owner of kz_norms). Wave B: 4, 5. Wave C: 7 + re-grade by a reviewer who did not implement.
