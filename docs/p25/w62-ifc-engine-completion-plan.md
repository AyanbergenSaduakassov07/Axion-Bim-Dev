# W62 — IFC audit engine: completion plan for an unsupervised pilot (2026-12-21)

> **Status update (2026-12-21):** Packages #1 (claims guard), #3 (`axiom doctor`), #4 (coverage statement), #5 (`СП РК 2.02-101-2022` added to register as `source_unavailable`), #6 (`/livez` + `/health` counts + alert webhook), #7 (backup rotation `--keep` + `scripts/restore_drill.sh`), #8 (`needs_input_findings` + `reference_findings` wired into audits, excluded from gate), #9 (export presets), #10 (`docs/pilot/runbook.md`, `docs/pilot/scope.ru.md`, integrity-hash wording in `report.html.j2`), #11 (partial clash timeout handling in `_shared_pairs`), and #13 (`test_bsi_upstream.py` already present) are implemented. Register now has **41 documents**, **205 of 248 checkable clauses** implemented (waves 7–12 merged, wave 13 on `agent/w13`: 20 declared-condition rules in `geometry13.py`). Landing bSI counts updated to **71**. Remaining items require owner sign-offs, norm texts, live Revit/Archicad verification, or Wave 11+.

> **Status update (2026-12-25, done-gate):** Packages #2 (`apps/web/e2e/verdict.spec.ts` passed in CI e2e run 51662668890: 60 passed, 0 failed), #14 (`docs/standards/kz-sp-rk-1.02-11x.md` exists), #15 (register has no `needs_reading` flags; `tests/test_norm_register.py` passed) and #17 (`src/axiom/rules/kz_norms/geometry10.py` to `geometry15.py`; `tests/test_kz_norms_wave10.py` passed) are implemented. #12 is NOT done: `perf.spec.ts` is skipped without `AXIOM_PERF_IFC`, so no page budget has been measured (see Owner-blocked below).

Owner-blocked: #12 needs the large federation corpus (73 MB hospital model, not in git) and a local run of `AXIOM_PERF_IFC=<path> npx playwright test e2e/perf.spec.ts`; the budgets are unmeasured until then.
Owner-blocked: #16 needs Gosexpertiza (G-11) to state the match criteria and tolerances for the 6 "possible" 1.02-117 items; the 117 text gives none, so they stay `insufficient_data`.
Owner-blocked: #18 needs a human to run USACE COBie QC Reporter (Java) on one corpus model and record the result in `docs/standards/cobie-validation.md`; no third-party tool has checked Axiom's COBie output yet.


Base: `main` 9ccd6e8. Goal (owner): the IFC audit engine is finished and safe to run in a pilot with nobody from
Axiom in the room. All numbers below were measured on 9ccd6e8 unless marked **unknown**. In-flight lanes
(`fold`, `flake2`, `w9`, `ref`, `mem`, `w7`, `w8-routes2`) are not merged yet. Their results change the KZ counts.

## 0. Headline

- **KZ norms:** 83 rules registered (`NORM_RULE_IDS`) and 83 `implemented:` flags in the register. Both match
  one-to-one. 81 rules cover checkable clauses (2 cover `needs_input` clauses), so coverage is **81 of 237 checkable
  clauses (34 %)**. 156 checkable clauses remain: 131 geometry and 25 property. 62 clauses are `needs_input` and
  1 is `not_model`.
- **International:** 71 bSI validation rules (68 in `bsi*.py` + `BSI_PSET_RULES`). Every enabled upstream rule
  at pin `893f827` is ported. IDS 1.0 runs through IfcTester. Process standards are covered in part:
  ISO 19650 (UK NA naming, CDE status, TIDP/MIDP), COBie (export only), BCF (export and import).
- **The claims are stale.** `README.md` still says "65 of 237" and "58 buildingSMART rules", and it says the
  product is "not yet for unsupervised use". `docs/ROADMAP.md` S2 says 71.
- **A provenance hole.** `kz_fire` (16 rules) cites **СП РК 2.02-101-2022**. That document is not in
  `norm-register.yaml`, and its text is not in `data/sprk/`. The register holds СН РК 2.02-01-2023 and
  СП РК 2.02-102-2022 instead. **Unknown:** whether that edition exists and whether the rules' quotes were checked
  against a primary text.
- **Numbering conflict.** The roadmap calls the KZ specialist sign-off "G-22". In `credibility-plan.md`, G-22 is
  the COBie validator and G-10 is the specialist review. This plan uses G-10 for the sign-off.

## 1. Coverage matrix

### 1a. Kazakhstan (`standards/kz/norm-register.yaml`, 40 documents, 300 clauses, register `review_status: draft`)

| Document | Clauses | Rules | Left: geometry / property / input | Note |
|---|---|---|---|---|
| СН РК 2.02-01-2023 (fire) | 64 | 21 | 29 geometry, 26 property, 9 input in total (43 left) | largest open block |
| СП РК 3.02-107-2014 (public) | 41 | 11 | 30 geometry, 11 input in total (30 left) | ТЭП Прил. Б used by G2 |
| СП РК 3.02-101-2012 (residential) | 40 | 13 | 36 geometry, 2 property, 2 input | ТЭП Прил. А used by G2 |
| СП РК 3.06-101-2012 (МГН) | 26 | 11 | 24 geometry | plus 3 `kz_mgn` rules outside the register |
| СП РК 3.02-113-2014 (healthcare) | 26 | 7 | 22 geometry, 4 input | |
| СП РК 3.02-110-2012 (preschool) | 24 | 11 | 12 geometry, 6 property, 6 input | |
| СН РК 3.02-11-2011 (school) | 19 | 4 | 6 / 6 / 7 | СП РК 3.02-111 text missing (ЕГФНТД 404) |
| СП РК 3.02-108-2013 | 7 | 3 | 5 geometry, 2 input | |
| СП РК 3.02-109-2012 | 6 | 0 | 3 / 2 / 1 | |
| СН РК 3.02-13-2014 | 5 | 1 | 2 / 2 / 1 | |
| СП РК 2.02-102-2022 | 5 | 0 | 4 geometry, 1 input | |
| 13 small documents (2.04-xx, 3.02-07/08/09/10/37/137, 4.01/4.02, 3.02-01) | 37 | 1 | mixed | mostly thermal, roofs, utilities |
| СП РК 1.02-114 / 1.02-117 | 2 + 2 | 0 | 1 property, 2 input, 1 not_model | process; also tracked in the 117 map (33 of 50 checked, 6 possible, 11 process) and the Прил. Д/Е ИТЗ packs |
| СП РК 1.02-111/112/113/115/116/118–123 | 0 | 0 | not extracted | texts are in `data/sprk/`, coverage `bim_reference`; these are the KZ counterparts of ISO 19650 |
| СП РК 2.02-101-2022 (fire, cited by `kz_fire`) | not in register | 16 `KZ-FIRE` | — | see §0 |
| Order 225 (expert-conclusion form) | — | form only | — | `conclusion.py`, labelled a pre-check |

Status flags in the register: 37 documents `unverified`, 1 `source_unavailable`, 1 `superseded`, 1 `post_snapshot`,
and 14 `needs_reading` flags on single clauses. Not one clause is specialist-verified (G-10).

Remaining work by bucket, from w55 and refreshed against the 156: A (definitions, ~25) and E (site, roof and MEP,
~19) belong to lane `ref`. C (routes, ~60) belongs to lanes `w7` and `w8`. D (declared counts and classes, ~25)
belongs to lane `w9`. B (measurable) is mostly done in wave 6, and the leftovers are in `docs/p25/w56-stairs-skipped.md`.
**Unknown** until those lanes merge: how many of the 156 they close.

### 1b. International

| Standard | Claimed (README, UI) | Implemented (code) | Missing for "nothing missed" |
|---|---|---|---|
| ISO 16739 (IFC schema) | schema and where-rules | `schema_check.py`, `conformance.py` (IfcOpenShell validate, timeout), IFC2X3/4/4X3; IFC4X2/X1 return a clean 400 | parity with validate.buildingsmart.org on the corpus has not been measured (G-43) |
| bSI validation rules | "58" (README, stale) | 71 rules, all upstream fixtures agree (`tests/test_bsi_parity.py`, opt-in) | no check of upstream rules added after `893f827` (run `scripts/bsi_upstream.py`); curve-evaluation rules skipped |
| IDS 1.0 | yes | `ids/adapter.py` (IfcTester), `test_ids_conformance.py` | IfcTester upstream xfail D-14; **unknown** whether that xfail still exists |
| MVD | RV 1.2 scope | MVD-001/002 | IFC2X3 CV 2.0 scope is not checked (**unknown** whether it is claimed) |
| ISO 19650-1/2 | naming, status, CDE, TIDP/MIDP | `standards/naming.py`, migration 0034, `delivery_plan.py` | uses the UK NA, not the KZ СП РК 1.02-11x equivalents; BEP code order open (G-16); -4 and -5 not covered (not claimed) |
| ISO 7817-1 (LOIN) | UI label | `standards/loin.py` and `loin.yaml` per pack | packs are `draft` (G-10) |
| bSDD | classifier lookup | CLS-002/003 with a cache | no KZ classifier is published (G-15, external) |
| COBie 2.4 | export and QC | `report/cobie.py` (23 KB) with internal integrity checks | no public-validator cross-check (credibility G-22) |
| BCF 2.1/3.0 | export and import | XSD-valid export, `bcf_import.py` | real-tool round trip in Revit and Archicad not recorded (W46, owner machine) |
| Eurocode / СП РК EN | **not claimed** | only a free-text example in the calculation form; beam and frame are "Not for design" | keep it unclaimed; R6 needs a qualified engineer (G-34) |
| IEC 81346 / KZ-TIMSO | no | none | licence question to KazNIISA (owner) |

## 2. Unsupervised-pilot gap list

| Area | State on 9ccd6e8 | Gap |
|---|---|---|
| Honest verdicts | `insufficient_data` convention, D-59 "Decidable after", gate never passes on missing input | one-verdict check is unit-level only (`gate-reasons.test.ts`); **no e2e compares** revisions, MHI card, gate, report and certificate (exit gate 2) |
| Coverage statement | per-rule draft labels (`report/sources.py` DRAFT) | the report does not say how much of each norm was **not** checked (81/237, references, needs_input) |
| Claims | README and stats are stale | add a test that ties public numbers to the register and the code |
| Findings noise | lane `fold` (per-rule folding) in review | L1 (owner UI decision) still open |
| Error handling | subprocess jobs, crash and 900 s timeout end in `error`; corrupt IFC fails cleanly | Sixty5 clash (840 MB, 7 models) still hits 900 s after 1 of 7 pairs; the user sees only a timeout |
| Upload limits | `AXIOM_MAX_UPLOAD_MB=500`; `AXIOM_PROJECT_QUOTA_MB=0` (unlimited) | no disk quota or free-disk check by default; disk-full behaviour **unknown** |
| Auth | opt-in (`AXIOM_AUTH=off` by default); Host/Origin allowlist; login throttle | no preflight that enforces auth, quota and copilot-off in a pilot deployment; no TLS in `apps/web/nginx.conf` (needs a reverse proxy) |
| Backup and restore | `axiom backup` / `restore` with SHA verify and an empty-target guard | no schedule, no rotation, no recorded restore drill (R5 gate) |
| Monitoring | `/api/v1/health` only, behind auth | no unauthenticated liveness check, no job-failure count, no alert hook |
| Legal and disclaimers | MHI "not a safety assessment"; conclusion DISCLAIMER; certificate is an unkeyed SHA-256 | no construction-law citation in the report header; no data-residency statement; certificate wording must say "integrity hash, not ЭЦП" (G-50) |
| Copilot | 6 of 25 eval cases run (release-check 11) | must be off or labelled experimental in an unsupervised pilot |
| Exchange | BCF docs for Revit and Archicad exist | **no preset files**: no Revit IFC export config, no Archicad translator (W46 deliverable, exit gate 7) |
| Performance | tab switch about 31 ms; render on demand | owner still reports freezes; whole-app pass open (plan §E) |
| Docs | `revit.md`, `archicad.md`, `demo-script.md` | no runbook for the pilot operator, no "what Axiom does not check" page in Russian and Kazakh |

## 3. Work packages (ranked)

Lanes: **S** = Claude Sonnet, **X** = Codex, **A** = Antigravity (docs only). "Par" = can run in parallel with every
other Par package; **serial** packages touch `norm-register.yaml` or `kz_norms/__init__.py` and must wait for
`fold`, `w7`, `w8`, `w9` and `ref` to merge, then run one at a time.

| # | Package | Files | Runnable test | Lane | Par |
|---|---|---|---|---|---|
| 1 | Claims guard: README, README.ru and stats come from the register and the rule tuples (checks N/237, bSI count) | `scripts/coverage_stats.py` (new), `README.md`, `README.ru.md` | `tests/test_public_claims.py` fails when the README number ≠ the computed one | X | Par |
| 2 | One-verdict e2e: same decision on the revision list, MHI card, gate, HTML report and certificate | `apps/web/e2e/verdict.spec.ts` (new) | `npx playwright test e2e/verdict.spec.ts` | S | Par |
| 3 | Pilot preflight `axiom doctor`: exit ≠ 0 when auth is off with a non-local host, quota is 0, the backup dir is not writable, free disk < 2× max upload, or the copilot is on without `AXIOM_PILOT_COPILOT=1` | `src/axiom/preflight.py` (new), one subcommand in `src/axiom/cli.py` | `tests/test_preflight.py` | X | Par (owns `cli.py`) |
| 4 | Coverage statement in the report and on the gate page: per norm, checks run / references / needs input / not covered, with the draft label | `src/axiom/report/sources.py`, `report.html.j2`, `apps/web/src/pages/Gate.tsx` | `tests/test_report_coverage.py` + `Gate` unit test | S | Par |
| 5 | Fire provenance: put СП РК 2.02-101-2022 in the register (or re-cite KZ-FIRE to СН РК 2.02-01-2023 clauses); test that every `KZ-*` rule source exists in the register | `standards/kz/norm-register.yaml`, `src/axiom/rules/kz_fire/*` | `tests/test_norm_register.py::test_every_kz_rule_source_registered` | S | serial; needs the text (owner) |
| 6 | Monitoring: public `/api/v1/livez` (no data), job error and timeout counts in `/health`, optional webhook on job `error` | `src/axiom/api/app.py`, `src/axiom/services/jobs.py` | `tests/test_api_health.py` | X | Par |
| 7 | Backup rotation (`--keep N`) and a scripted restore drill that restores into a temp dir and opens the DB | `src/axiom/backup.py`, `scripts/restore_drill.sh` (new) | `tests/test_backup.py::test_rotation_and_drill` | X | after #3 (both touch `cli.py`) |
| 8 | `needs_input` rows: the 62 clauses show as `not_evaluated` with the input to supply, never silent | `src/axiom/rules/kz_norms/needs_input.py` (new), register flags | `tests/test_kz_norms_needs_input.py` | S | serial, after `ref` |
| 9 | Export presets: a Revit IFC export config (IFC4 RV, store GUID, base quantities, 1st-level boundaries, KZ psets) and an Archicad translator settings table | `standards/kz/revit-ifc-export.reference.json` (new), `docs/archicad.md` | `tests/test_export_presets.py` checks the required keys | X | Par |
| 10 | Pilot runbook, a "what Axiom does not check" page (RU/KK), a data-residency statement and the law citation; the certificate is worded as an integrity hash | `docs/pilot/runbook.md`, `docs/pilot/scope.ru.md` (new); certificate text in `report.html.j2` | `tests/test_report.py` asserts the wording | A (docs) + S (template) | Par |
| 11 | Clash on large federations: split per model pair into child jobs, or report partial results before the timeout | `src/axiom/services/clash.py`, `clash_worker.py` | `tests/test_clash_partial.py` (fixture with a forced timeout) | S | Par |
| 12 | Whole-app performance pass: per-page budgets (Overview, Explorer, Quality, Clash, Comparison) | `apps/web/e2e/perf.spec.ts`, the slowest pages | `npx playwright test e2e/perf.spec.ts` | S | Par |
| 13 | bSI upstream drift: diff upstream HEAD against `893f827`, port new or changed enabled rules | `src/axiom/rules/bsi*.py`, `rules/data/bsi/` | `tests/test_bsi_upstream.py`, parity with `AXIOM_BSI_RULES_DIR` | X | Par |
| 14 | СП РК 1.02-11x map: quote and classify the clauses of 1.02-111/112/113/115/116 the same way as the 117 map | `docs/standards/kz-sp-rk-1.02-11x.md` (new) | review only (docs) | A | Par |
| 15 | Resolve the 14 `needs_reading` flags from the source texts | `norm-register.yaml` | `tests/test_norm_register.py` | A then S | serial |
| 16 | 1.02-117: close the 6 "possible" items (G-11) | per `docs/standards/kz-sp-rk-1.02-117.md` | new cases in the 117 tests | S | Par |
| 17 | Next KZ geometry wave from the leftovers of `w54`/`w56` after the merges | `src/axiom/rules/kz_norms/geometry10.py` to `geometry15.py` | `tests/test_kz_norms_wave10.py` | X | serial |
| 18 | COBie: pick a public validator and cross-check one corpus model | `docs/standards/cobie-validation.md` | **unknown** until a validator is chosen | A | Par |

## 4. Owner-only items

1. **G-10:** a KZ specialist signs off `norm-register.yaml`, the KZ-FIRE and kz_mgn table, and the Прил. Д/Е packs.
   Until then every KZ rule stays "draft, not verified" (the roadmap calls this G-22, see §0).
2. Get the texts for СП РК 2.02-101-2022 (or confirm it is the wrong citation) and СП РК 3.02-111-2012 (ЕГФНТД 404).
3. **G-11:** a meeting with Gosexpertiza to get their model checklist.
4. **G-40/G-42:** one design institute, wave-1 models under NDA, signed feedback. **G-41:** a validation study.
5. Exit gate 3: one engineer who has never used the app reaches a verdict and a BCF in ≤ 10 minutes, recorded.
   Exit gate 8: ≥ 90 % of the remarks confirmed on a real model set.
6. W46: run the preset exports and the BCF round trip in real Revit and Archicad.
7. **G-50** ЭЦП through NCALayer; **G-52** audit-log export approval, KZ hosting and data residency;
   **G-53** penetration test and software registry.
8. A native linguist pass on the RU/KK UI; a KZ structural engineer on the beam and frame checks (or hide them in the pilot).
9. KazNIISA licence for KZ-TIMSO (IEC 81346); confirm the current editions of the construction and personal-data laws.
10. The L1 findings-UI decision; OK for a public release.
