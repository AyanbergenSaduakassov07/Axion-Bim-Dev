# Real-model assessment — 2026-11-21

**Verdict:** Axiom runs reliably on real enterprise IFC: 23 revisions in 6 projects, 758 API steps, no crashes after
5 fixes. It is a credible **information-quality and coordination aid**. A practising BIM coordinator or structural
engineer would not yet use its clash list, delivery gate or beam check to make decisions without the P20 work
below. The main problems are signal-to-noise, calibration and missing engineering inputs. The pipeline itself is
sound.

Raw run data: [benchmarks/RESULTS-enterprise.md](../../benchmarks/RESULTS-enterprise.md). How to reproduce it:
`scripts/real_models_demo.py` against a running API (see the README Demo section).

Severity marks: **P0** blocks real use; **P1** needed before an engineer relies on it; **P2** quality and comfort.
Status: ✅ done · 🟡 partial · ⬜ open.

## 1. How the app performed

| Area | Result | Mark |
|---|---|---|
| Robustness | 23/23 uploads ingested and audited. 5 defects found and fixed with regression tests (8361468, a39d19e) | ✅ |
| Speed | 65 MB model audited in 30 s; clash on 6 Schependomlaan models (12,242 hits) in 112 s on a laptop | ✅ adequate for one user |
| Viewer | 65 MB model interactive in about 30 s cold; 28 km Chesapeake corridor in about 50 s; 0 console errors | 🟡 cold load is slow |
| Languages | Findings and reports in en/ru/kk on every revision | ✅ (native review still pending) |
| Exchange | BCF 3.0 and 2.1 from audits and clash runs on every project | ✅ (external import pending, owner) |
| Beam check | 891 of about 1,900 real beams now give a derivable span (it was 0 before the fix) | 🟡 inputs missing (C3) |
| Gate | All 22 building revisions `rejected`, Chesapeake `undecided` | ⬜ not calibrated (C2) |
| Clash | Correct geometry, but 12,242 hits on one project is not usable as a list | ⬜ no triage (C1) |

## 2. What a civil-engineering / BIM expert would say

This is written from the view of a BIM coordinator and a structural engineer reviewing the output. It is an
internal critique, not an external review; the qualified-engineer gate (R6) is still open.

### P0 — blocks real use

1. **Clash output is noise, not a work list.** ⬜ C1
   - 71% of the Schependomlaan hits (8,638 of 12,242) are the architect's design model against the subcontractor
     models it already contains: the same building twice.
   - 5,432 hits are under 50 mm, and only 28 are over 0.5 m. The largest class pairs are IfcSlab–Proxy (2,717),
     IfcCovering–Proxy (1,239) and IfcWall–IfcWallStandardCase (989), which are mostly modelling overlaps, not
     coordination problems.
   - A coordinator would expect: model-pair selection or a clash matrix; class and discipline ignore rules;
     grouping by storey, system or element; a status workflow (new / active / resolved / approved); and
     comparison between runs.
2. **The gate rejects every real vendor export.** ⬜ C2 (owner decision)
   - Rejections come mostly from IFC-SCHEMA where-rule violations that Revit and ArchiCAD routinely write
     (IfcWallStandardCase.WR1, UniqueQuantityNames).
   - A gate that rejects everything gets switched off. Exporter-level schema findings should not block by default
     at the concept and design stages. Blocking should come from project requirements (IDS, project rules), with
     schema violations reported and counted.
   - The stage policy needs calibration on this corpus. The owner decides the defaults.

### P1 — needed before an engineer relies on it

3. **The beam check takes I and E from the user, not from the model.** ⬜ C3
   - Real beams carry the profile (HEA180, IPE…) and the material in IFC. The check should derive I, E, A and
     self-weight from IfcProfileDef and IfcMaterial when they are present, and show their source.
   - 267 Clinic beams are refused because Axis and Body disagree by more than 1 mm. Real exports offset the axis
     to the top flange or the grid. The tolerance and the offset handling need an engineer's review.
   - There is still no ULS utilisation, load combinations or code reference. That is correct for "Not for design",
     but it is the obvious next question from any engineer (R6 owner gate).
4. **Georeferencing says "differs", not by how much.** ⬜ C5
   - Report the offset between models in metres and degrees, the project base point and the survey point, so a
     coordinator can tell a 290 km error from a 2 cm one.
5. **Quantities stop at class, storey and material.** ⬜
   - Cost and tender work needs a breakdown by classification system (Uniclass, OmniClass, NL-SfB on
     Schependomlaan) and by type.

### P2 — quality and comfort

6. **Viewer navigation with a Mac trackpad.** ✅ fixed 2026-11-21
   - Before: pinch changed the lens zoom without moving the camera; two-finger scroll could only dolly, so you
     could not pan or walk into rooms.
   - Now: pinch walks toward the cursor through the model, two-finger scroll pans, and a mouse wheel still
     dollies (`apps/web/src/viewer/trackpad.ts`).
7. **Viewer is single-model.** ⬜ C4
   - It needs a federated view of several disciplines, the clash pair shown in 3D, a section box, a measure tool,
     and a better fit for very long models (Chesapeake framed at the top edge).
8. **Skipped clash shapes are only in the server log.** ⬜ C1
   - Show the count and the GlobalIds on the run, so a user knows which elements were not checked.
9. **IFC4X3 infrastructure has no domain rules.** ⬜
   - Alignment, linear placement and stationing checks are absent. Chesapeake gets only generic rules.
10. **Opportunity: 4D.** ⬜
    - Schependomlaan's Synchro week models show the design changing week by week. Revision comparison already
      tracks this; a timeline view would use it.
11. **National requirement packs.** ⬜ owner
    - Kazakhstan (SN RK / SP RK) packs need sourced standards from the owner. Axiom does not invent them.

## 3. What was done about it

- The five run defects: fixed, merged and pushed at 5a60240.
- Trackpad navigation: fixed in this change.
- Everything else became stage P20 "Real-model hardening" in [docs/roadmap.md](../roadmap.md), with an execution
  prompt in [prompts/P20-real-model-hardening.md](../../prompts/P20-real-model-hardening.md).

## Correction 2026-11-22

The Revit ARC/STR IfcSite reference locations are 25.85 km apart. The earlier distance in item 4 came
from the fractional-arcsecond parsing bug fixed in C5.
