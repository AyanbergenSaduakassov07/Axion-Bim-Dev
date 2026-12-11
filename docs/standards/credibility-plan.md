# Credibility plan: every gap a BIM expert would find, and the path to close it

Written 2026-12-05 after the owner asked for an app "100 % reliable and based on real standards, so BIM experts have no
doubt how it operates". It extends [plan.md](plan.md) (S0–S5) and the
[expert panel](../assessment/2026-11-30-expert-panel.md). Gap IDs `G-xx` are referenced from the
[roadmap](../roadmap.md).

"100 % reliable" is written here as testable claims, never as a slogan:

1. Every decision cites a published source and clause, or the customer's own ИТЗ/EIR line.
2. Every check has a known-answer test, and where the source publishes test files, parity with them.
3. No result is a pass when inputs were missing (`insufficient_data` / `not_evaluated`), and the coverage gap is shown.
4. The score method, weights and their calibration evidence are published, versioned and reproducible.
5. Independent experts have scored the same models and their agreement with Axiom is measured and published.

Items marked "(verify)" were not checked against primary sources on 2026-12-05.

## 1. Gap register

Severity: **P0** = an expert or regulator rejects the tool. **P1** = needed before an engineer relies on it.
**P2** = quality and reach.

### 1.1 Decision and score

| ID | Sev | Gap | Today | Close by |
|---|---|---|---|---|
| G-01 | P0 | The MHI floor can still reject a delivery | `GatePolicy.min_score = 80` in `score/gate.py`; weights are Axiom's own | The decision uses only cited requirements; MHI becomes advisory (§2) **Done 2026-12-05 (D-60).** |
| G-02 | P0 | Weights are not calibrated | 20/20/15/15/15/5/10 by owner judgement (D-15) | Expert elicitation plus validation study (§2.4) |
| G-03 | P0 | Counting is per check result, so large classes dominate | 5,000 fittings without material outweigh one missing storey | Score per requirement, element share inside it (§2.2) **Done 2026-12-05 (D-60).** |
| G-04 | P1 | Unevaluated checks are invisible in the number | Coverage is reported beside the score, not inside it | Show the score as an interval [lower bound, upper bound] (§2.3) **Done 2026-12-05 (D-60).** |
| G-05 | P1 | Doc drift: D-15 says warnings are left out of the score, the code counts them as misses since 2026.11-4 | `docs/DECISIONS.md` D-15 | Supersede D-15 with the v2 decision record **Done 2026-12-05 (D-60).** |
| G-06 | P1 | Scores from different rule sets look comparable | Config version stored, but the UI shows one number | Show the requirement-set id and version next to every score; no cross-set comparison **Done 2026-12-06 (T57):** requirement-set id beside MHI; comparisons across sets give no delta. |

### 1.2 Standards content

| ID | Sev | Gap | Today | Close by |
|---|---|---|---|---|
| G-10 | P0 | The KZ packs have not been reviewed by a specialist | ИТЗ buildings 0.2 and MEP 0.1 are `draft` | Review by a KZ BIM specialist, then `verified` status |
| G-11 | P0 | No Gosexpertiza checklist | 1.02-117 mapped: 33 of 50 checked, 6 possible, 11 process | Meeting with Gosexpertiza; profile matches their internal list |
| G-12 | P0 | The model is not checked against the project documentation (СП РК 1.02-117 п. 7.2.3) | None | Sheet and schedule cross-check: IFC against PDF/DWG schedules (quantities, room lists, marks) **Partly done 2026-12-06 (T64):** room schedule (number, name, area) and door/window schedule (mark, count) CSV checked against IfcSpace / IfcDoor / IfcWindow, API `schedule-check` and a Rooms page panel. **W39 (2026-12-10):** quantity schedule (`ifc_class,type,unit,quantity`; pcs/m/m²/m³ from base quantities in SI, 2 % tolerance, partial/unknown quantities never pass). **W40:** input as comma/semicolon/tab text (Revit schedule exports: title lines skipped, decimal comma, unit suffixes checked against the column) or XLSX upload (first sheet, macro-free, size caps); blank areas/counts are not evaluated, never matched; vector PDF tables (multi-page, repeated headers, text-strategy fallback; scanned PDFs refused, no OCR) and ru/kk column headers (`Наименование`, `Площадь, м²`, `Саны` …; unit in the header must match). Still open: DWG (export to PDF/XLSX first), OCR of scanned sheets |
| G-13 | P1 | Stage LOD/LOI by object type is incomplete | Table Е.1/Е.2 cited per specification; Annex Д (LOD) only partly covered | Full Annex Д/Е packs per stage (П / РП / РД) and object type **Partly done 2026-12-07 (W22):** Annex Д LOD per object and stage (табл. Д.1 and Д.2: 13 elements; Д.3: 7 MEP elements) in the KZ LOIN files and the LOIN panel, condensed from the source text. **W23:** advisory LOD-001 checks a positive room height quantity and LOD-002 checks a material and positive thickness for each wall layer. Both run for the KZ building pack at РП/РД, outside MHI and required-rule completeness. **W33 (2026-12-08):** LOD-003 checks a positive room area quantity (Д.1 «Помещение», точная площадь) and LOD-004 checks layer material and thickness on slabs and CEILING/FLOORING/ROOFING coverings (Д.1 «Пол», «Потолок», «Кровля»); same advisory placement as LOD-001/002. A stage-split IDS is not built: Annex Е (LOI) is one table for П, РП and РД (sources.yaml `requirement_basis`), so stage differences live in Annex Д and are checked by the LOD rules. Door/window opening type (Д.1) is not checked: IFC2X3 stores it on the style, IFC4 on the occurrence. Open: KZ specialist sign-off. |
| G-14 | P1 | No LOIN structure | Partly done 2026-12-07: both KZ packs carry `loin.yaml` (purpose, actors, geometry facets, documentation, each with source and status); milestones come from pack stages and objects plus alphanumeric information from the IDS; `GET /standards/packs/{id}/loin`; validated in tests/test_loin.py. ISO 7817-1:2024 edition 1 (2024-06) confirmed on iso.org 2026-12-07; EN ISO 7817-1:2024 supersedes EN 17412-1:2020. Geometry detail, dimensionality and location now cite СП РК 1.02-114-2018 п. 7.1, 7.6, Прил. Г and Д (sha256 re-checked). W21: the Standards picker shows a collapsed LOIN panel per pack (`LoinPanel.tsx`). Open: appearance and parametric behaviour not stated by any KZ source found | Packs structured per ISO 7817-1:2024 (was EN 17412-1) LOIN: purpose, milestone, actor, object, geometry/alphanumeric/documentation |
| G-15 | P1 | Classification codes are not validated | CLS-001 checks presence only | bSDD lookup for Uniclass, OmniClass, the KZ classifier (verify one exists) and КСИ; offline cached dictionary **Partly done 2026-12-06 (T66):** advisory CLS-002 checks Uniclass 2015 and OmniClass code format offline, outside the score; dictionary existence (bSDD cache) and КСИ open. T70: optional bSDD dictionary cache (`axiom bsdd-cache`) and advisory CLS-003 existence check; КСИ still open (no bSDD dictionary found). |
| G-16 | P1 | ISO 19650 coverage is partial | UK NA container naming | Status and revision codes, CDE states (WIP / shared / published / archived), information delivery plan check **Partly done 2026-12-06 (T63):** optional suitability and revision codes on upload (migration 0034), CDE state from UK NA 2021 profile 0.2, advisory ISO19650-STATUS-001. T69: TIDP/MIDP CSV check against delivered containers (stateless). W22: optional BEP suitability order (`suitability_order`, lowest first) ranks codes inside one CDE state; codes outside it fall back to CDE state order. |
| G-17 | P1 | No MVD profiles | **Done 2026-12-07 (W21):** Axiom's writers (`authoring.Building`, `concept`) declare `ViewDefinition [ReferenceView_V1.2]` via `authoring.new_ifc4()` and pass MVD-001/002; rectangles are written as IfcIndexedPolyCurve area profiles, and `beam_inputs` keeps rectangle shear for axis-aligned 4-point outlines. 2026-12-07: advisory MVD-002 (`rules/mvd.py`) checks IFC4 files declaring ReferenceView_V1.2 against the 412 entity types of RV 1.2 Annex B (types only, not concept templates). The test factory writes RV-conformant arbitrary profiles; `Spec.rectangle_profiles` opts beam section tests into IfcRectangleProfileDef. 2026-12-06: advisory MVD-001 (`rules/mvd.py`) checks that the header ViewDefinition is a final view in the buildingSMART MVD Database for the file's schema (draft DTV and the 2008 `CoordinationView` keyword warn as not final); entity scope is checked for IFC4X3 RV/AbV (IFC430/431) and IFC2X3 CV 2.0 (SPS001). Axiom's own writers kept ifcopenshell's draft DTV header until W21 | Open: RV 1.2 concept templates (mvdXML rules beyond entity types) |
| G-18 | P1 | Remaining buildingSMART rules | 54 rules ported with full parity; GRF004/005/007, IFC101, LIP002 and curve rules skipped | pyproj for GRF; geometry kernel for LIP002; track upstream releases in CI **Partly done 2026-12-06 (T65):** GRF004/005/007 ported with pyproj (57 rules). W22: IFC101 ported (58 rules; all five upstream fixtures agree); the bSI ruleset version now hashes the rule set. Upstream tracking: weekly workflow bsi-upstream.yml (scripts/bsi_upstream.py) fails when a ported rule changes upstream. W31 (2026-12-07): LIP002 ported with the IfcOpenShell geometry kernel (59 rules; all six upstream fixtures agree; parity 1,115 passed). W34 (2026-12-08): SPS003, SPS008 and the layout-to-geometry cross-checks ALB021–023, ALS010 ported (65 rules; parity 1,248 passed); then topology checks GEM001 (closed-shell edge use) and BRP002 (connected face set is one component) (67 rules; scoring 2026.12-8 maps `bSI-BRP*` to geometry integrity). W35 (2026-12-08): BRP003 planar faces (Newell plane at ~128-bit precision, one verdict per face set; all five fixtures agree) and SWE001 profile self-intersection (kernel-tessellated boundary, numpy box sweep for upstream's rtree; all 25 fixtures agree); 69 rules, scoring 2026.12-9. Then ALS016/017 alignment segment continuity (warnings; kernel function evaluator at segment ends; the vertical gradient compares slopes, where upstream raises; all 11 fixtures agree): 71 rules, every enabled upstream rule ported. IFC105 is @disabled upstream |
| G-19 | P1 | No design-norm checks expertise also reviews | Partly done 2026-12-08: МГН from СП РК 3.06-101; advisory fire screening from СП РК 2.02-101-2022 in `kz_fire.py`. For doors marked `Pset_DoorCommon.FireExit`, §§5.2.1 and 5.2.3 cover clear height and the technical-floor exception, and §5.2.2 covers the 0.9 m clear width floor. §§5.3.11–5.3.12 screen stair tread and riser dimensions for review. W38 (2026-12-10): §5.3.9 flight width 0.9 m floor from the body footprint (minimum-area rectangle; the side farther from treads × tread is the width; curved flights need a hand check) and §5.3.17 2.2 m headroom from `Pset_StairFlightCommon.Headroom`. **W39:** KZ-FIRE-007 §5.2.2 1.2 m exit width from the peak `Pset_SpaceOccupancyRequirements.OccupancyNumber` of the spaces bounding the exit (>50 persons → fail with the Ф1.3/Ф1.4 caveat; 16–50 → class unknown). **W40:** KZ-FIRE-008 §5.3.9 1.35 m flight width when any storey above the first holds more than 200 persons (sum of space OccupancyNumber per storey; basements and the first floor excluded; partial data never passes). **W41:** KZ-FIRE-009 §5.2.9 formula (1) checks the farthest pair of evacuation doors bounding a room against the minimum derived from the outer footprint perimeter and exit count. Missing geometry or placements yield insufficient data. Travel distances and fire compartments remain open. **W41 (T10):** KZ-FIRE-010 §5.3.9 Ф4.1 1.80 m (4–5 storeys) and Ф1.1 1.35 m from `Pset_BuildingCommon.OccupancyType`. **W42 (T12):** KZ-FIRE-009 formula (2) for corridors, D = long side of the footprint's minimum rectangle. **W42 (T13):** KZ-FIRE-011 §5.3.16 intermediate landing ≥ 1 m in straight stairs, flights paired by geometry. **W43 (T14):** KZ-FIRE-012 screens Annex Д.5 residential corridor sections ≤ 30 m from the space footprint. **W43 (T18):** KZ-FIRE-015 screens §§5.3.1–5.3.2 corridor clear height ≥ 2.0 m and width ≥ 1.0 m or 1.2 m using the space footprint, height quantities or body, and occupancy of rooms sharing corridor doors. **W43 (T19):** KZ-FIRE-016 screens for modelled guards on evacuation stairs above 0.45 m (§5.3.7, with a 5 mm tolerance) and records whether the IFC indicates handrails (§5.3.8). **W43 (T16):** KZ-FIRE-013 screens Annex Д.6 table 1 apartment door → stair distance: straight-line lower bound > 40 m fails, otherwise not evaluated. **W43 (T17):** KZ-FIRE-014 screens the §5.2.4 two-exit minimum for rooms above the general, Ф1.1, or basement and plinth storey occupancy threshold by counting bounding IFC doors marked FireExit. | Fire safety and evacuation (СН РК / СП РК 2.02 series, verify numbers), room areas and heights from the brief, fire compartments. Rule-based on IFC data, never a structural verdict |
| G-20 | P2 | No international packs | None verified | Singapore IFC+SG (public tables), UK (Uniclass, COBie UK), NL ILS, NO Statsbygg, DE BIM Deutschland, US NBIMS / COBie, China GB/T 51212 / 51301, RU СП 328/331/333 for RU-norm customers in KZ |
| G-21 | P2 | Infrastructure | IFC4X3 opens; 17 alignment rules | Road, rail and bridge packs; KZ infrastructure norms (1.02-117 excludes infrastructure, п. 1.3) |
| G-22 | P2 | COBie is export only | Partly done 2026-12-06 (T67): internal QC integrity checks; a public validator cross-check is still open | COBie check against a public validator (verify which) |

### 1.3 Engineering checks

| ID | Sev | Gap | Today | Close by |
|---|---|---|---|---|
| G-30 | P0 | Clash uses one tolerance for every pair | Hard clash depth > 10 mm everywhere | Clash matrix per discipline pair: tolerance, clearance, insulation and maintenance zones, responsible party **Partly done 2026-12-06 (T55):** `pair_settings` per model pair (tolerance, clearance, responsible), editable per pair in the clash panel (T58); insulation and maintenance zones were already built: hard clashes inflate by the insulation thickness the model records (`clash/insulation.py`, P23 T10; unknown thickness is reported, never assumed) and named IfcSpace maintenance zones run as a clash mode (`clash/zones.py`, T44: inside = soft, crossing = hard). **W39:** per-pair `insulation: false` in hard mode skips recorded insulation for that pair (rows marked `off`). **W41 (T8):** zones runs take per-pair zone-name globs (`pair_settings[].zone_names`, directed zone→element pairs; a pair with no matching zone is reported, not passed); the zone model may also be its own element source. Matrix complete for the four pair settings. |
| G-31 | P1 | Clash noise | Thousands of hits on real sets; grouping exists | Default grouping by element pair, system and storey; known-answer corpus with measured false positives and negatives **Partly done 2026-12-06 (T60):** grouping by IFC system (IfcSystem assignment) beside element, storey and class pair; known-answer false-positive corpus open. **W24 (2026-12-07):** 25-case known-answer corpus (`tests/fixtures/clash_corpus.py`, `scripts/clash_corpus_report.py`, `docs/standards/clash-corpus.md`): precision 1.00, recall 0.92 across hard, insulation, clearance and zones; the one miss was two coincident duplicate solids in different models. **W26:** duplicate fallback (bbox match within 2 mm + equal volume/tessellation) reports them as hard clashes with reason `coincident duplicate`; 26 cases, precision 1.00, recall 1.00. **W40:** non-box duplicates match across tessellations by volume, surface area, centroid and central second moments (extrusion vs triangulated L-prism, 1.5 mm shift); mirrored, rotated and equal-volume T-prisms stay apart; 31 cases, precision 1.00, recall 1.00. **W41-T11:** the BVH missed solids nested with coplanar caps (16-gon vs 64-gon round, r 200 inside r 210, the shared-stem L-prisms that were mislabelled as no-hit); a nested-bounds fallback ray-casts centroids into both closed meshes and reports `nested solid`; round members at different chord tolerances are overlaps, not duplicates; 38 cases, precision 1.00, recall 1.00. Open: real-model labelled sets. |
| G-32 | P1 | Clash speed on large federations | The 214 MB hospital timed out at 900 s because every model was meshed again for each pair; fixed 2026-12-05 (mesh once per run) | Benchmark at 500 MB and 1 GB inside the 8 GB cap; progress reporting; parallel pairs **Partly done 2026-12-06 (T61):** clash job reports progress per model pair (jobs.progress, shown on the run button); 500 MB / 1 GB benchmark and parallel pairs open. **W27 (2026-12-07):** `benchmarks/clash_scale.py` + `RESULTS-clash-scale.md`: 4-model federation, 200 MiB passes in 176 s at 3.2 GiB RSS; projection puts 500 MiB at the 8 GiB cap and 1 GiB over it (memory-bound, mesh cache holds every model). **W29:** root cause was a native BVH leak per pair (IfcOpenShell 0.9 disowns the tree); fixed → 200 MiB peak 1.8 GiB (−42%); 500 MiB projects ~4.5 GiB (inside cap), 1 GiB ~9 GiB (just over). **W35 (2026-12-08):** federations above 700 MiB clash each pair in an isolated worker process (`clash_worker`, `AXIOM_CLASH_WORKERS` for parallel pairs, timeout kills the process group); identical results to in-process (tests); 200 MiB isolated: 364 s with 1 worker, 206 s with 3 workers, peak ≈ in-process because one pair is half of a 4-model federation (`RESULTS-clash-scale.md`). Open: measured 500 MiB/1 GiB on a ≥32 GiB host, lighter mesh cache. |
| G-33 | P1 | Rooms and openings (1.02-117 п. 8.1) partly covered | Spaces as zones (wave 10) | Space boundary closure, room area against brief, openings without a host or void **Partly done 2026-12-06 (T62):** advisory OPN-001 (opening without host, IFC4 mandatory inverse) and OPN-002 (door/window fills no opening), outside the score; area against brief exists (Rooms page, `rooms.check_programme`). **T68:** advisory SPB-001 flags spaces without boundaries when the export writes any; geometric closure open. **T73:** advisory SPB-002 checks closure geometrically: the vector-area sum of a space's planar polygon boundaries (IfcCurveBoundedPlane, 2nd level) must vanish within 1 % (Gauss); spaces with curved or missing boundary geometry are not applicable, and faces must be oriented consistently. |
| G-34 | P2 | The beam and frame checks are demos | Labelled "Not for design" | Keep the label; R6 with a qualified engineer only |

### 1.4 Evidence and validation

| ID | Sev | Gap | Today | Close by |
|---|---|---|---|---|
| G-40 | P0 | No independent users | AI review and the owner only | One KZ design-institute pilot on wave-1 projects; signed feedback |
| G-41 | P0 | No study of agreement with experts | None | Validation study (§2.4) |
| G-42 | P1 | Test models are public samples, not KZ deliveries | buildingSMART, OpenIFC and Revit samples | KZ project corpus under NDA; failures documented |
| G-43 | P1 | No tool cross-check | None | Run the same models through Solibri / BIMcollab Zoom / validate.buildingsmart.org and explain every difference |
| G-44 | P2 | Demo data integrity | Duplicates removed, corrupt Clinic MEP dropped, files restored after an external deletion on 2026-12-05 | Seed verifies SHA-256 against a manifest; store integrity check at startup **Done 2026-12-06 (T56):** `axiom store-check [--full]`, startup scan → `/api/v1/health.store_missing`, seed manifest `demo/real/manifest.sha256.json`. |

### 1.5 Platform for a regulator

| ID | Sev | Gap | Today | Close by |
|---|---|---|---|---|
| G-50 | P0 | No legal signature | Unkeyed SHA-256 certificate | ЭЦП through NCALayer; signed report |
| G-51 | P0 | No submission path | **Partly** — W25 draft package `GET /audits/{id}/submission` + `axiom submission` (IFC, HTML/JSON report, BCF 3.0, ИТЗ/IDS snapshots, certificate, `manifest.json` `axiom-submission/0-draft`) | Official Qportal / epsd.kz format and API once Gosexpertiza shares one |
| G-52 | P0 | Single node | SQLite, token login | PostgreSQL, SSO, hosting in KZ, air-gapped install, audit-log export **Partly done 2026-12-07 (W32):** `axiom user export-log` writes every audit entry oldest first as JSONL or CSV, filtered by project and UTC date. Entries are not signed. PostgreSQL, SSO, KZ hosting and air-gapped install remain open. |
| G-53 | P1 | No security review or registry paperwork | None | External penetration test; software registry requirements (verify) |

## 2. Score v2: how assessment and weighting should work

The single change that removes most expert doubt: **decide by requirement, score by requirement, publish the
weights and their evidence.**

### 2.1 Two outputs, never merged

1. **Decision**: `accepted`, `accepted_with_comments`, `rejected`, `returned_unreviewed` (1.02-117 п. 7.3) or
   `undecided`. It comes only from requirements with a cited source: IFC schema, buildingSMART normative rules, the
   project ИТЗ/EIR (IDS), and national-norm packs with `verified` status. A required requirement that fails rejects
   the delivery. One that could not be evaluated leaves the decision `undecided`. Weights never affect the decision,
   and a high score never offsets a failed mandatory requirement.
2. **Score (MHI v2)**: an advisory progress number for one requirement set. It shows how far a revision is from full
   compliance and lets two revisions of the same model be compared.

### 2.2 Unit of scoring: the requirement

For each requirement *r* (an IDS specification, a buildingSMART rule, a norm clause):

- `A_r` = elements it applies to, `P_r` = elements that pass.
- Compliance `c_r = P_r / A_r`. A model-level requirement (schema, project setup) is 0 or 1.
- Each requirement counts once, whatever the number of elements. 5,000 fittings move one requirement, not the whole
  score.

### 2.3 Weights and aggregation

`MHI = 100 · Σ w_r · c_r / Σ w_r`, computed per discipline (AR, КЖ/КМ, ОВ, ВК, ЭО/ЭМ, ...) and overall.

The requirement weight `w_r = k_r · d_g`:

- **k_r, obligation class from the source text.** 3 = mandatory by law, a normative norm clause or the ИТЗ
  ("обязательно", "shall"). 2 = required by the project ИТЗ/EIR. 1 = recommended or informative annex. Derived from
  the source, not chosen by Axiom.
- **d_g, group weight** of the information group the requirement belongs to: identification, geometry,
  spatial, classification, alphanumeric properties, materials, documentation. Fixed by expert elicitation
  (§2.4), stored in the versioned config together with the panel record.

Missing evidence is shown, never hidden:

- **Lower bound**: a requirement that was not evaluated counts as `c_r = 0`.
- **Upper bound**: it counts as `c_r = 1`.
- The UI shows `MHI 84 [71–90]`. A narrow interval means the score is trustworthy, a wide one means "check more first".

Additional rules:

- **Non-compensation**: an open mandatory fail shows the score with a "blocked" label. The score is never presented
  alone.
- **Comparability**: every score carries its requirement-set id, version and config hash. The UI refuses to compare
  scores across different sets.

### 2.4 Calibration and validation (the evidence experts will ask for)

1. **Elicitation.** A panel of at least 5 practitioners: Gosexpertiza reviewers, design-institute BIM managers, and one
   international BIM coordinator.
   - They set the group weights `d_g` with AHP pairwise comparison, consistency ratio below 0.10.
   - The panel, dates and raw matrices are published.
2. **Validation set.** 30 or more real deliveries, mixed by stage and discipline, including bad ones.
   - At least 3 experts score each one independently on a 1–5 scale per discipline, without seeing Axiom's output.
   - Inter-rater agreement is reported (Krippendorff's α).
3. **Targets.**
   - Rank correlation between MHI and the expert mean: Kendall τ ≥ 0.7.
   - Decision agreement with expert accept/reject: ≥ 95 %. Every disagreement is reviewed, and the cause is a
     documented rule fix or a documented limit.
4. **Sensitivity.** Moving each `d_g` by ±20 % must not reorder the validation-set ranking by more than a published
   amount.
5. **Recalibration.** Yearly, or whenever a pack changes major version. Old audits keep their config version.

## 3. Execution path

Phases V and M are new. S1–S5 are from [plan.md](plan.md). The order is set by what blocks expert trust first.

| Step | Phase | Closes | Exit gate |
|---|---|---|---|
| 1 | **M1 score v2 core** | G-01, G-03, G-04, G-05, G-06 | MHI out of the decision. Per-requirement scoring with obligation class from pack metadata, interval display, D-15 superseded. Known-answer tests for every formula branch. **Done 2026-12-05 (D-60, config 2026.12-5)**; G-06 done 2026-12-06. Obligation from pack metadata done 2026-12-06 (D-61): normative 3 only for verified requirements in verified packs; inactive until G-10 review. |
| 2 | **S1 KZ verified** | G-10, G-11, G-13 | KZ specialist signs off the Annex Д/Е mapping; Gosexpertiza checklist received and mapped; packs move to `verified` |
| 3 | **V1 pilot** | G-40, G-42 | One design institute runs wave-1 projects; findings and failures documented |
| 4 | **M2 calibration** | G-02 | AHP panel done; `d_g` published with consistency ratio < 0.10 |
| 5 | **V2 validation study** | G-41, G-43 | 30+ models, τ ≥ 0.7, decision agreement ≥ 95 %, cross-check against Solibri and the bSI validation service published |
| 6 | **R4+ clash matrix** | G-30, G-31, G-32, G-33 | Per-pair tolerances; known-answer clash corpus; 500 MB federation inside 15 min and 8 GB |
| 7 | **S1b documentation match** | G-12, G-19 | IFC against schedules and room lists; fire and evacuation rule pack with clause citations |
| 8 | **S2 / S3 core standards** | G-14, G-15, G-16, G-17, G-18, G-22 | LOIN-structured packs, bSDD codes, ISO 19650 status and CDE, MVD profiles, remaining bSI rules |
| 9 | **S5 regulator platform** | G-50, G-51, G-52, G-53 | ЭЦП signing, Qportal package, PostgreSQL + SSO + KZ hosting, external security review |
| 10 | **S4 international packs** | G-20, G-21 | Each pack checked against its published source and one outside user per region |

Steps 1 and 2 run in parallel: 1 is code, 2 is owner and specialist work. Steps 3 to 5 make the score defensible.
No public claim of "validated" or "Gosexpertiza-ready" before step 5 passes.

## 4. Owner actions

1. Recruit the KZ BIM specialist (step 2) and the 5-person panel (step 4).
2. Ask Gosexpertiza for their internal checklist, sample returned submissions and any Qportal API.
3. Sign one design institute for the pilot, with an NDA for its models.
4. Get a Solibri licence (trial or academic) for the cross-check.
