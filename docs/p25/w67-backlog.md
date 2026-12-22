# W67 backlog: everything still to do on the IFC module, plus the portfolio (2026-12-22)

Companion to [w67-a-plus-plan.md](w67-a-plus-plan.md) (grades, waves). This file is the full checklist, minor items included.
Owner goal: the IFC auditing module is 100% perfect before CAD-to-BIM starts. Status: nothing below is done unless ticked.
All specialist and officials reviews so far are simulated AI reviews, not the G-10 KZ specialist sign-off.

## Portfolio vision (owner, 2026-12-22)
One company, several startup-grade products, each able to stand alone:
1. **IFC auditing** (this module): first, must be finished and A+ before anything else.
2. **CAD-to-BIM**: after (1) is complete.
3. **Agentic building** of CAD and BIM files: after (2).
4. Later, to be discussed: features competitors lack and that have strong construction product-market fit (for example operations). No scope decided. Do not start before the owner sets it.

## A. Agent-doable engineering
### A1. Findings still open from audits
- [ ] Typed `basis` (derived/declared) on FindingOut; per-row "declared by the designer" chip in web and report (officials H1).
- [ ] Advisory-gate reason line also in the HTML/MD report, not only the web (H4).
- [ ] `report/submission.py:20,:59` default to ru and ru format note (H7).
- [ ] 401 sign-in form keeps its state (webux deferred).
- [ ] Unused i18n catalog keys cleanup, e.g. "Deliveries rejected".
- [ ] Beam: MEDIUM-1, 3, 5, 6; rolled symmetric section in a rotated frame; continuous/cantilever; SLS/ULS split; IFC material pset reading; polygon validation; L/250 limit from a real source.
- [ ] Reports: raw English keys in the HTML reproducibility table (rest of them), English CSV/XLSX headers, CSV negative numeric strings get a leading apostrophe, CSV header is no longer line 1 (BOM + disclaimer row), print layout and Excel never opened by a human.
- [ ] `conclusion.run_header`: timestamps without timezone are read as server-local.
- [ ] Precheck wording leftovers (other labels read as questions).
- [ ] Landing: mock "ACCEPTED" SVG, landing build never run on merged main.

### A2. Backend and operations
- [ ] Atomic caps: per-user job cap and quota checked in the same transaction as the insert; multi-process-safe blob discard (DB-level, replaces the in-process RLock).
- [ ] Cancel endpoint; round-robin queue fairness; blob cleanup for jobs marked `interrupted` at restart.
- [ ] Audit log covers downloads; tamper-evident log (hash chain).
- [ ] Multipart upload spool directory off /tmp; startup disk check.
- [ ] Tokens created before the expiry change (`expires_at` NULL) backfilled.
- [ ] Error-message catalogue instead of inlined en/ru/kk text in 429 bodies.
- [ ] Catch-all ValueError/LookupError handlers in `api/app.py` become typed; `Literal` types for `JobOut.status` and `error_code`.
- [ ] Pagination on list GETs; migration 0039 FK indexes; `date.today()` to UTC.
- [ ] `routes.py` (970 lines) split; document `AXIOM_CLASH_WORKERS`, `AXIOM_CLASH_ISOLATE_MB`.
- [ ] A running job's bytes counted twice in quota (errs safe): fix.
- [ ] 41 stale worktrees (14 GB) pruned; branches `agent/perf` and `agent/p20-claude-next-steps-2` kept.

### A3. KZ norms (sole owner at a time of `norm-register.yaml`, `kz_norms/*`, README count text)
- [ ] Document the new `Axiom_KzNorm` inputs FireCompartmentCount, UndergroundStoreyCount, LiftUse in `norm-audit-2026-12-22.md` and onboarding (they turn old models' results to insufficient_data).
- [ ] 2.02-01 4.2.21 and 3.02-137 9.4; the four `kz_mgn` 3.06 clauses; truncated-quote clauses; clauses needing unsupplied inputs.
- [ ] 4.4.3.3 ELEVATOR treated as passenger lift (check LiftUse path); 5.2.2 noise on doors with FireExit unset; `_exit_door` misses DOUBLE_DOOR_SLIDING and IFC4 LIFTING*.
- [ ] `DECLARED_BASIS` label only on `properties.py` PASS; add to geometry6/10/11/12/15.
- [ ] `_l1_window` is O(n²) over windows; fix if models get large.
- [ ] Nothing reads the register's `basis:` field in `src`; wire it up.
- [ ] Second independent AI review of all declared rules; later the real G-10 sign-off.

### A4. Verification runs (never done)
- [ ] Playwright e2e on merged main (the webux ru-default change pinned `axiom.lang=en` in `playwright.config.ts`).
- [ ] Real browser walk (Playwright MCP) as an official would: upload, verdict, certificate, export.
- [ ] Docker compose + TLS pack locally; Postgres migration run; perf run on the 73 MB hospital IFC; real multi-thread upload.
- [ ] Upstream bSI GRF004/GRF007 verification; COBie validator (needs a JDK); `job-errors.test.jsx`.
- [ ] CI: e2e + public-claims + done-gate + perf smoke on every push.

## B. Owner-blocked (agents cannot close)
G-10 KZ specialist sign-off; G-11 checklist; register texts for СП РК 2.02-101-2022 and 3.02-111-2012; Kazakh native review of all KK text; named engineer and the СП РК EN 1990/1993 texts for the beam check; a pilot institute; a named support contact; retention period and hosting location; ЭЦП integration decision; pentest; public release OK (Apache-2.0 chosen; history carries the owner's gmail and Co-authored-by trailers, `public` remote is no_push); exact Opus/Sonnet 5.6 model IDs; real Revit/Archicad BCF round trip; W62 plan rows #2, #12, #14-#18 need honest `Owner-blocked: #n` lines.

## C. Usability evidence
- [ ] Session with 2-3 non-technical officials (real, not simulated).
- [ ] One unmoderated pilot run at an institution without support calls.
- [ ] Re-grade by a reviewer who did not implement.

## D. After the IFC module is A+
- CAD-to-BIM: needs its own contract, reuse survey in memory `structra-reuse-survey`.
- Agentic building of CAD/BIM files.
- Portfolio item 4: discussion with the owner first.
