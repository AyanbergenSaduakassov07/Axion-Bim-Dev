# Enterprise and landmark models: full-capability run (2026-11-21)

**Result:** 23 real IFC revisions in 6 projects, 0.3–65 MB, IFC2X3, IFC4 and IFC4X3. Every capability ran against
every revision:

- upload, ingest and audit;
- tree, elements and search;
- quantities by class, storey and material, plus CSV;
- findings in en/ru/kk, gate and health index;
- reports in JSON, CSV, HTML (en and ru), BCF 3.0 and BCF 2.1;
- query packs, revision comparisons and the R6 beam check;
- project clash runs with BCF, and the 3D viewer.

758 API steps, all of them `ok` apart from the expected copilot 403 (egress off). The run found 5 real defects,
all fixed with regression tests in `8361468` and `a39d19e`.

Harness: a scratch probe script against the running API, auth off, egress keys blanked, one process on an
Apple-silicon laptop. Upload time is wall clock for upload, ingest, audit, geometry pass and comparison.
IFC files are not committed; licences vary (docs/release-check.md row 14).

## Models and sources

| Demo project | Models | Source |
|---|---|---|
| 2 Schependomlaan, Nijmegen | Synchro 4D weeks 26/30/37, BERNTS steel, V&L structure, HB utilities, WILLEMSEN precast, GEELEN slabs V1/V3 | buildingSMART Schependomlaan dataset (github.com/openBIMstandards/DataSetSchependomlaan) |
| 3 Medical-Dental Clinic (US Army ERDC) | Architecture r1 and revB, Structure, HVAC (the 126 MB MEP file on ifc-bench has a 640 KiB block of NUL bytes and does not parse) | buildingSMART sample files (CC BY 4.0) |
| 4 Autodesk Revit samples | Advanced Sample Project, Basic Sample House | github.com/andrewisen/bim-whale-ifc-samples |
| 5 buildingSMART Revit office | ARC, ARC_FireRatingAdded, STR | github.com/buildingSMART/Certification-datasets |
| 6 European real buildings | TU Wien Vienna permit model, KIT Institute (AC20-Institute-Var-2), Esplanades AR v18 (the former "Schependomlaan design model" was the castle file; removed 2026-12-05) | researchdata.tuwien.ac.at/records/wzp90-dmf60; downloads.steptools.com/docs/stpfiles/ifc/ |
| 7 Chesapeake Bay Bridge-Tunnel | IFC4X3 corridor, 28 km, 17,553 elements | buildingSMART IFC4.3 examples |
| West Riverside Hospital | ARC, STR, mechanical, plumbing, electrical, fire alarm, sprinklers (IFC4, 214 MB) | OpenIFC repository (Univ. of Auckland), W. Solihin, CC BY 3.0 |
| LTU A-House, Luleå | ARC redesign, STR, plumbing, sanitation, heating, cooling, air, ducting, voids (IFC2X3, 419 MB) | DURAARK (tib.eu); licence not confirmed, local testing only |
| Autodesk 210 King Street | Architecture (IFC2X3, 148 MB) | Autodesk Research, published for unrestricted use; DURAARK mirror |

## Timings

| Model | MB | Upload → audited s |
|---|---|---|
| Sch_Week37 | 65.1 | 30.3 |
| Revit_BasicHouse | 52.7 | 39.4 |
| IFC_Schependomlaan | 49.3 | 30.3 |
| Revit_AdvancedProject | 44.3 | 26.3 |
| Sch_HB_Utilities | 34.5 | 13.2 |
| Clinic_HVAC | 26.9 | 17.2 |
| Chesapeake (IFC4X3) | 26.3 | 35.3 |
| Clinic_Structural | 19.1 | 15.1 |
| 15 more, 0.3–15 MB | — | 2.0–14.1 |

| Clash run (hard, 10 mm) | Models | Hits | s |
|---|---|---|---|
| Schependomlaan | 9 revisions (latest per model: 6) | 12,242 | 112 |
| Clinic | 3 | 3,452 | 65 |
| buildingSMART office | 2 | 1 | 24 |

3D viewer (Playwright, cold): Week37 (65 MB) is interactive in about 30 s and Chesapeake in about 50 s, with
0 console errors and warnings. Projects 4 and 6 are deliberately not clashed: they group unrelated buildings.

## Defects found and fixed

1. **Beam span unavailable on every real beam (0 of ~1,900).** Real exports write the Axis as a Curve2D
   IfcPolyline, an IfcIndexedPolyCurve, or an IfcMappedItem. All of these are now accepted, and the result is
   891 derivable spans.
   - Breakdown: Clinic 471/738, Revit STR 340/370, V&L 80.
   - The rest are refused by contract: Axis/Body disagree by more than 1 mm, the beam is not horizontal, or the
     beam is Brep-only.
2. **Clash blocked on IfcSite lat/long.** Coordinated sets have Revit defaults (Abu Dhabi) and sites that differ
   by 2–3°. Now only differing IfcMapConversions fail; the rest is a warning (D-58).
3. **IFC-SCHEMA findings named "For instance:".** Header and entity violations now take the entity name. One-time
   effect: their identity keys change, so earlier triage on those findings goes stale.
4. **One unprocessable shape killed a whole clash run.** A Schependomlaan utilities proxy with a curve-only
   GeometricSet Body caused it. Such shapes are now skipped and logged (5 in that run).
5. **Mapped Axis with a 2D target crashed the analysis job.** This was found in review. It now returns
   `insufficient_data`.

## Gate outcomes

All 22 building revisions are `rejected`, and Chesapeake is `undecided`. The reasons are genuine:

- **IFC-SCHEMA WR violations in the vendor exports:** IfcWallStandardCase.WR1, UniqueQuantityNames, and others.
  This is why models that were `accepted_with_comments` in RESULTS-heavy/popular (before the IFC-SCHEMA rule) are
  now rejected.
- **MHI below the minimum** on Schependomlaan design weeks and WILLEMSEN (52.4–75.9).
- **`ids_not_evaluated`:** the sample structural IDS does not apply to these models.

## Known gaps (not fixed)

- Viewer camera fit on very long infrastructure (Chesapeake) frames the corridor at the top edge; zoom-to-fit
  fixes it.
- Skipped clash shapes are logged but not shown on the run.
- Beam-check deflections use the user's I value; on real beams the demo's dummy I gives large deflections.
