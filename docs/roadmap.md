# Axiom BIM roadmap — updated 2026-12-15

This roadmap applies to Axiom BIM only. Structra and the Axion shell are outside this delivery sequence. Axiom is currently a local IFC quality and revision tool. The target is a private, evidence-based BIM engineering workbench with controlled edits, bounded analyses, and an optional agent interface. See [target architecture](architecture.md).

## 🚨 URGENT — standards-first engine (P23, owner decision 2026-11-30)

Axiom checks only against published, validated standards (ISO 16739, IDS, ISO 19650, bSDD, national norms such as
СП РК 1.02-114/117) and the customer's own ИТЗ/EIR. Axiom's own rules and MHI become advisory and stop blocking by
default. This work runs **before** further R6–R8 work and before any landing vision pillar ships. Critique,
architecture, standards inventory and phases S0–S5: [docs/standards/plan.md](standards/plan.md). Expert-panel review:
[docs/assessment/2026-11-30-expert-panel.md](assessment/2026-11-30-expert-panel.md). Prompt:
[P23](../prompts/P23-standards-engine.md).

| Phase | Outcome | Status |
|---|---|---|
| **M score v2 + V validation** | Decision only from cited requirements; MHI v2 scored per requirement with obligation class, interval for unevaluated checks, AHP-calibrated weights, validation study against independent experts. Full gap register G-01…G-53 and execution path: [credibility-plan](standards/credibility-plan.md) | M1 done 2026-12-05 (D-60: MHI advisory, per requirement, obligation 3/2/1, low–high interval); S1 KZ verification next |
| **Q correctness** | Expert-panel fixes: unflagged ×1000 quantities, score that rewards unclassified/unchecked models, deletion counted as resolved, gate rejecting every real export ([panel](assessment/2026-11-30-expert-panel.md)) | wave 1 **merged 2026-11-30** ([contract](archive/p23/contract.md)): Q1, Q2, Q3, Q4, Q6; wave 2 **merged**: Q5, Q9; wave 3: Q8 merged, engineer review pending ([contract](archive/p23/contract-wave3.md)); Q7 merged (spaces as zones: wave 10 T44, 2026-12-03) |
| S0 truth | No claim beyond code; gate blocks only on validated sources; source + clause on every finding | started: landing/README ITZ claims fixed, `standards/` packs with provenance test; wave 1 merged: S0-a gate stops blocking on Axiom rules; wave 2 merged: S0-b provenance, S0-c pack resolver, S0-d landing roadmap labels (dce777f, deploy pending) |
| S1 Kazakhstan | Gosexpertiza-ready pre-check for wave-1 objects (СП РК 1.02-114 Д/Е by stage, Gosexpertiza profile, ИТЗ builder, ЭЦП signing, Qportal package) | started 2026-12-02: texts obtained (ЕГФНТД); KZ MEP pack 0.1 draft (Е.3–Е.6); 1.02-117 mapped ([doc](standards/kz-sp-rk-1.02-117.md)); base-grid check, XLSX quantities; wave 9: model sections (7.2.2), property consistency (Б.1-14), МГН from СП РК 3.06-101 (Б.1-18), findings XLSX and property grouping (Б.1-7/21/25). Open: KZ specialist review, Gosexpertiza meeting, pilot institute |
| S2 validated core | buildingSMART validation rules, MVD profiles, certification | 73 bSI rules ported (bSI 981a206 W62: RFT000, TAS000; P23 T17/T21/wave 5; GRF004/005/007 with pyproj in T65; IFC101 W22; LIP002 W31; SPS003/008, ALB021–023, ALS010, GEM001, BRP002 W34; BRP003, SWE001, ALS016/017 W35); MVD-001 header view check (wave 19), MVD-002 IFC4 RV entity scope (W21) |
| S3 dictionaries + process | bSDD, ISO 19650 naming/status, COBie, BCF import/API | ISO 19650 UK NA naming, suitability/revision codes, CDE states, TIDP/MIDP plan check, bSDD cache + CLS-003, BCF import, COBie export (wave 19); open: KZ classifier in bSDD, BEP code order, COBie check (G-15/G-16/G-22) |
| S4 international packs | SG, UK, NL, NO, DE, US | planned |
| S5 government deployment | on-prem, PostgreSQL, SSO, KZ hosting | with S1 pilot |

Execution order: wave 1 (Q1–Q4, Q6, S0-a; four parallel worktrees, two Codex + two Claude) → wave 2 (S0-b, S0-c, S0-d, Q5,
Q9) → wave 3 (Q7, Q8, S3 BCF import) → S2 → S3 → S4. S1 starts the day the owner has the СП РК 1.02-114/117 texts;
S5 starts with a ministry pilot. Owner actions that unblock: buy СП РК texts, Gosexpertiza checklist + Qportal API,
one pilot design institute, landing deploy.

## IFC audit module: done gate (accepted 2026-12-15, lead decision under owner delegation)

The audit module freezes (bug fixes only) when all five hold; then CAD-to-BIM starts.

1. Every file in the corpus reads end to end or fails with a clean error (62 of 63 today; `Clinic_MEP.ifc` is corrupt). Report: [w52-corpus-sweep](p25/w52-corpus-sweep.md).
2. Verdicts are honest: missing data gives `insufficient_data`, never a guess.
3. Full suite green on `main` after the last change (2,585 collected; full run 2026-12-15: 2,461 passed + 2 stale-test failures fixed in 0f19bb4, 75 skipped, 1 xfailed).
4. The norm step stays cheap on large models. Measured 2026-12-15 on all 11 readable files over 60 MB: it adds under 0.3 s and 25 MB each. The 4.6 GB / 38 s peak on `sixty5/arc.ifc` comes from `extract` (+2 GB, 33 s) after opening the file (1.8 GB), not from norms; extract memory is tracked under G-32.
5. Review leftovers: L3 (door exit-role fallback) fixed 2026-12-15. M1 (no elements of a class reports `not_applicable`) ruled out: it is the engine-wide convention. L1 (one `insufficient_data` row per element when a scope property is absent everywhere) kept per element on purpose: an expert needs element-level evidence, and grouping by rule is a UI concern. Not a verdict error.

Owner items outside the gate: KZ specialist sign-off of `standards/kz/norm-register.yaml` (G-22), audit-log export approval (G-52), pilot institute, ЭЦП.

## CAD-to-BIM (started 2026-12-15; frozen as separate product 2026-12-21)

CAD-to-BIM is a separate product (bug fixes only in `src/axiom/cad/` until the IFC audit engine ships). Full plan, interface contract and start gate: [cad-to-bim-product-plan.md](cad-to-bim-product-plan.md).

Goal: turn a 2D plan into a reviewable IFC so the audit module can check projects that arrive as drawings.

- Slice 1 (done 2026-12-15, merged 09209ef; Opus review found 3 high and 5 medium issues, all fixed with regression tests): DXF in, IFC4 out. Thin-rectangle wall outlines and closed room polygons become `IfcWall` and `IfcSpace`; units come from `$INSUNITS` or an explicit override, never a guess; unsupported entities produce warnings, not silent drops. CLI: `axiom cad-to-ifc`.
- Slice 2 (done 2026-12-15, merged 361869f; review found 4 high and 3 medium, all fixed with tests): wall centre-lines from LINE pairs (a face can take several partners; leftover length warns), door and window blocks to openings placed by the block's real extent, wall gaps at doors bridged, overlaps and out-of-range widths skipped with a warning. Slice 2b (2026-12-16): storeys from layer-name markers (L2, 2F, 2 этаж), MINSERT arrays expanded. Not done: storeys from files or geometry, block-level units, per-storey heights.
- Slice 3: DWG via a converter (ODA or LibreDWG, licence check first), then PDF vector plans.
- Output is concept geometry marked as derived from CAD. Findings on such a model carry the source as evidence, and the KZ review labels it unverified.

## 🚧 Pilot hardening (P25, from the 2026-12-12 pilot audit)

The audit found that the engine is ready for a pilot, but an engineer cannot yet run a review on their own. P25 fixes the four blockers:

- the clash 3D view highlights nothing;
- findings are too noisy;
- the gate verdict disagrees between pages;
- uploading is hard to find.

It also fixes the tab-switch freezes on big models, the engineering UX, the Revit/Archicad export presets and rule provenance.

It runs inside P23, ahead of S2–S4. The exit gate (one verdict everywhere, performance budgets, an unaided engineer reaching a verdict in ten minutes, every KZ rule citing its clause) has to hold before the external pilot (G-40). Plan, waves W44–W47 and owner actions: [docs/p25/plan.md](p25/plan.md).

## Product rule

Every result identifies its model revision, rule or calculation version, inputs, evidence, applicability, and evaluation state. Missing inputs yield `insufficient_data` or `not_evaluated`, never a pass. MHI remains an information-quality measure. Structural adequacy requires a supported and validated analysis workflow with stated assumptions and qualified human review.

## Sequence and release gates

| Stage | User outcome | Delivery work | Exit gate |
|---|---|---|---|
| R0 — private development copy | Existing public portfolio stays available; current code and plans move to a new private working repository | Inventory branches and tracked content; create private repo from current reviewed branch; document remotes and release flow | Private repo contains commit history, roadmap and prompts; original public repo remains public and unchanged |
| R1 — trusted audit | Every finding explains what was checked and why | Rule source/version/applicability; IFC conformance, IDS, project and geometry categories; outside pilot; BCF import check | Known-answer fixtures; no false pass for missing inputs; target BIM tool imports BCF |
| R2 — governed requirements | Projects select approved requirements | Validated, versioned YAML vocabulary and rule packs; typed read queries; local evidence | Invalid or unverified mappings refuse; pack versions reproduce results |
| R3 — controlled editing | Users correct model data manually or by prompt | Typed operations; properties and classifications first; preview, approval, new IFC revision, diff and undo | Original hash retained; unrelated elements unchanged; IFC round-trip and checks pass |
| R4 — spatial coordination | Users see actionable geometry conflicts | Evaluate clash library; tolerance and coordinate policy; federated-model support | Known clash and clearance fixtures; measured false positives and negatives |
| R5 — secure team deployment | Project teams work with controlled access | Auth, project permissions, backup/restore, quotas, resource limits, audit logs; database scaling from measured load | Unauthorized access rejected; restore drill; worker recovery verified |
| R6 — bounded engineering analysis | Engineer reviews one supported calculation | Choose jurisdiction, structural system, load cases, solver and analysis model; reference cases | Qualified engineer reviews benchmark and tolerances; missing inputs block conclusions |
| R7 — concept authoring | Prompts produce editable concept IFC | Structured brief, visible assumptions, constrained IFC primitives, validation and revision | IFC validity and project checks; clearly labeled concept status |
| P20 — real-model hardening | Clash list, gate and beam check usable on real vendor exports | Clash triage (pairs, ignore rules, grouping, status), gate calibration, beam inputs from IFC profile and material, federated viewer, georeference offsets ([assessment](assessment/2026-11-21-real-models.md)) | Schependomlaan clash under 2,000 groups; owner-approved gate policy; corpus rerun has 0 failed steps |
| R8 — digital twin | Model assets link to lifecycle data | Customer-backed inspection or sensor use case; asset identity, time and provenance model | Real owner, data rights and measurable user benefit |

Stages express dependencies, not dates. P20 comes from the [real-model run](../benchmarks/RESULTS-enterprise.md) (23 enterprise and landmark IFCs, 2026-11-21) and runs before further R6–R8 expansion. R1–R3 form the first product release path. R5 must precede any untrusted-network or team launch. R6–R8 are separately validated expansions; they do not imply that generated buildings are construction-ready.

## Current limitations and closure

| Limit | Closure |
|---|---|
| MHI is not structural safety or code compliance | Preserve its meaning; R6 adds explicit, bounded engineering checks |
| GlobalId-only revision matching | P22 (2026-11-30): confidence-scored candidate matches, editor confirms, re-compare applies them; finding events follow confirmed matches (T4); rejections persist across re-compares (T5) |
| Clash runs are correct but noisy: 12,242 hits on Schependomlaan, 71% the design model against its own subcontractor models | P20 C1: model pairs, ignore rules, grouping, status workflow |
| The gate rejects every real vendor export (exporter schema where-rule findings block) | P20 C2: stage policy calibration, owner decides defaults |
| Beam check takes I and E from the user; no ULS or code combinations | P20 C3 derives section and material from IFC; R6 engineer gate for design checks |
| Viewer has no section tool | P20 C4 federated view; Mac trackpad navigation fixed 2026-11-21; point-to-point measure P22 T2 |
| Edits limited to properties and classification (P17); no BCF import | R3 widens edit operations on demand; R1 verifies outbound BCF; inbound sync is a later scoped feature |
| Token auth, backup, quotas on one SQLite server (P18, D-57) | R5 next: SSO/password login, shared database and queue when measured load needs them |
| Copilot quality and privacy unproven | R2 typed tools, local-only default, consent controls and language evaluation |
| Limited independent user and model evidence | R1 and later gates require outside users, independent IFCs and documented failures |
| No operational twin | R8 only after a customer-backed asset-data use case |

## Repository and release policy

The existing Axion-Bim GitHub repository stays public as the portfolio version. Create a separate **private** repository from the current reviewed development branch, including this roadmap and prompts. Use the private repository as the source of new development. Publish selected safe releases to the existing public repository only after review. The public repository already has history and cannot be made secret retroactively. The private copy needs no public model data beyond what is already in the source branch; never add customer IFCs, credentials or private evaluations to either Git history. The semantic dashboard's co-author license is unresolved; reuse its design pattern, not its code. See [Codex and Claude workflow](agent-workflow.md).

## Execution prompts

P14–P22 are done; P19 R6/R7 first slices are in, R8 waits for an asset owner. **P23 (standards-first engine + track Q) is the active phase**; waves 1–7 merged (wave 7 pilot follow-ups 2026-12-02); wave 8 (S1 start, 2026-12-02) merged: KZ MEP pack, 1.02-117 map, base-grid check, XLSX quantities, RU/KK review, frame2d chord deflection; wave 9 (1.02-117 gaps, 2026-12-02) merged: 30 of 50 requirements checked, 9 can check, 11 process; wave 10 (2026-12-03) merged: report cap and copilot paging in SQL, copilot Stop cancels the server loop, CI actions on Node 24, spaces as clearance zones. See [prompts/INDEX.md](../prompts/INDEX.md) for status. Each has a bounded deliverable and gate. Revisit later stages after real user feedback.
