# P23 — Standards-first engine (URGENT)

Goal: every check that can block a delivery comes from a published standard (cited to the clause), the customer's
ИТЗ/EIR in IDS, or an owner-signed policy. Plan, architecture and inventory: [docs/standards/plan.md](../docs/standards/plan.md).
Expert findings to fold in: [docs/assessment/2026-11-30-expert-panel.md](../docs/assessment/2026-11-30-expert-panel.md).
Wave 1 is frozen in [docs/archive/p23/contract.md](../docs/archive/p23/contract.md) (Q1, Q2, Q3, Q4, Q6, S0-a). Waves 2–3 are frozen after it merges; one worktree per task.

| Wave | Tasks | Worker | Status |
|---|---|---|---|
| 1 | T1 Q1 quantities · T2 Q4 withdrawn | Codex | running |
| 1 | T3 S0-a + Q2 gate/score · T4 Q3 + Q6 IDS version, CLI | Claude | running |
| 2 | S0-b provenance · S0-c pack resolver · S0-d landing labels · Q5 stage · Q9 georef | split at contract | after wave 1 |
| 3 | Q7 clash · Q8 beam · S3 BCF import ([draft contract](../docs/archive/p23/contract-wave3.md)) | T10 Codex, T11 Claude, T12 after T10 | after wave 2 |
| 4 | T17 bSI rules · T18 beam reasons + BCF e2e · T19 large-model benchmark · T20 schema timeout · T21 bSI alignment ([contract](../docs/archive/p23/contract-wave4.md)) | T17 Claude, T18–T21 Codex | merged |
| 5 | T22 bSI georef · T23 header/semantics · T24 psets/qtos · T25 representation/MVD ([contract](../docs/archive/p23/contract-wave5.md)) | Codex (T25 finished by Claude) | merged |
| 6 | T26 S3 ISO 19650 container naming ([contract](../docs/archive/p23/contract-wave6.md)) | Claude (Codex out of quota) | merged |
| — | S1 Kazakhstan | Claude | unblocked 2026-12-01 (ЕГФНТД free texts); KZ pack 0.2 from Прил. Е; S1-b from 1.02-117 next |

| Task | Deliverable | Gate |
|---|---|---|
| S0-a gate truth | `project_rule`/`heuristic` findings never block unless the stage policy opts in; MHI shown as advisory | Corpus rerun shows changed verdicts with reasons; no missing-input check passes |
| S0-b provenance surfaced | Source document, edition and clause on findings, HTML/BCF reports and certificate | Known-answer tests; certificate hash covers the source list |
| S0-c pack loading | Project picks packs from `standards/` (resolver: jurisdiction × object type × stage); pack id@version in audits | `tests/test_standard_packs.py` green; pack hash in certificate |
| S0-d landing vision labels | Build/MCP, DWG→IFC, Twin marked as roadmap on the landing | Owner review, deploy |
| S1-a KZ LOD/LOI packs | СП РК 1.02-114 Прил. Д/Е → IDS per stage П/РП/РД and object type, each spec with clause | Texts in hand (ЕГФНТД); 0.2 covers Е.1/Е.2 for buildings; MEP Е.3–Е.6 open; clause per spec; reviewed by a Kazakh BIM specialist |
| S1-b Gosexpertiza profile | Submission checklist report: opens, ИТЗ, documentation match (manual attestation first), clashes | Gosexpertiza feedback recorded |
| S1-c ИТЗ builder | Form → IDS from the template, KK/RU/EN | Output passes IDS XSD and the pack test |
| S2 | buildingSMART validation-service rules, MVD profiles | Parity on bSI sample files |
| S3 | bSDD codes, ISO 19650 naming/status, COBie, BCF import/API | Round trip with Revit/ACC/BIMcollab |
| S4 | IFC+SG, UK, NL, NO, DE, US packs from public sources | Each verified against its source |
| S5 | On-prem, PostgreSQL, SSO, KZ hosting | Security review, load test |

## Track Q — engineering correctness (URGENT, from the expert panel; runs in parallel with S0)

| Task | Fixes | Deliverable | Gate |
|---|---|---|---|
| Q1 quantities trust | EX-01, EX-08, EX-10 | Plausibility on every Qto value; suspect rows flagged and kept out of totals; "no Qto" message; rebar mass | Revit STR known answers: the 146,939 m³ slab and 65.6M m² beam rows flagged |
| Q2 honest score | EX-02, EX-05, EX-06 | Classification scored or shown as %; "not applicable to N% of elements"; MHI labelled or capped at low entity coverage | Clinic 0% classified ≠ 100; MEP and bridge show coverage |
| Q3 IDS version | EX-03 | Schema-mismatch warning; multi-version example IDS | IFC2X3 model with IFC4 IDS explains why |
| Q4 withdrawn event | EX-04 | `withdrawn` finding event, excluded from resolved | Clinic revB: 50 withdrawn, 0 resolved |
| Q5 stage required | EX-07 | Stage chosen at upload; severity mapped to bSI validation | Real exports not rejected by default for exporter where-rules |
| Q6 CLI output | EX-09 | Summary default, `--findings` | Revit STR under 60 lines |
| Q7 clash depth | EX-15, EX-20 | Clash inside one model, clearances > 0.5 m, insulation, issue workflow | Known-answer fixtures |
| Q8 beam check | EX-16 | Limits with assumptions, or demo label everywhere | Engineer review |
| Q9 georef | EX-17 | IFC2X3 map conversion, tolerance compare, KZ CRS list | Revit offset known answer kept |

Standards items from the panel: EX-12 → S1, EX-13 ЭЦП/Qportal → S1/S5, EX-14 → S5, EX-18 → S3, EX-19 → S2.

Rule for every worker: never write a requirement without its source text in hand. Unknown → `pending_source`.
