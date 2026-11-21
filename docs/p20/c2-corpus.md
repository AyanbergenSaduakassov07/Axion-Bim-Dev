# P20/C2 corpus rerun: gate before and after the stage policy

Run 2026-11-21 on a copy of `demo/real/data/axiom.db` (23 public enterprise models plus the Demo Tower fixtures,
latest audit per revision). The gate is computed at read time, so no audit was rerun: each revision was read once
with the stage unset (same result as `working` / `as_built`, and the same as before C2) and once at `concept`
(same as `design`). Scripts: `corpus.py` and `blockers.py` in the lead's scratchpad, not committed.

## Result

Of 28 revisions, 3 change: `rejected` → `undecided` (Esplanades v18, BERNTS steel, buildingSMART office
structure). None becomes `accepted`, because no IDS applies to these models (`ids_not_evaluated`) and some have
unresolved required checks. 20 stay `rejected`, 5 stay `undecided`. Missing-input checks did not pass anywhere.

The owner's decision (where-rules report only) covers a smaller share of the vendor findings than the assessment
suggested. Most remaining blockers are **schema-layer** findings (inverse, cardinality and type rules) that the
exporters also write. Whether those should also be report-only at concept and design is an open owner question
(Q1 below).

## Still blocking at concept/design (critical `fail`, after relaxing where-rules)

| Findings | Revisions | Rule |
|---:|---:|---|
| 916 | 2 | IFC-SCHEMA GlobalId base64 validation (`$`-prefixed GUIDs, Synchro), mis-named `schema:On instance:` |
| 508 | 2 | IFC-SCHEMA IfcRelSpaceBoundary.RelatedBuildingElement |
| 269 | 2 | IFC-SCHEMA IfcPropertySet.DefinesType |
| 72 | 2 | IFC-SCHEMA IfcFurnitureType.AssemblyPlace |
| 24 | 3 | IFC-SCHEMA IfcStair.ShapeType |
| 17 | 1 | IFC-SCHEMA IfcSite.CompositionType |
| 10 | 1 | IFC-SCHEMA RepresentationMaps |
| 9 | 2 | IFC-SCHEMA IfcRoot.UR1 (duplicate GlobalId; always blocks) |
| 8 | 1 | GEO-002 |
| 8 | 2 | IFC-SCHEMA RelatedObjects |
| 4 | 4 | IFC-SCHEMA IfcLocalPlacement.PlacesObject |
| 3 | 3 | IFC-SCHEMA IfcMaterialLayer.ToMaterialLayerSet |
| 2 | 2 | IFC-SCHEMA IfcExtrudedAreaSolid.StyledByItem |
| 2 | 2 | IFC-SCHEMA misc (`For instance:`, IfcShapeRepresentation.RepresentationMap) |

## MHI floor at concept/design (contract amendment)

`score_below_minimum` still appears at concept for 8 revisions: Schependomlaan design weeks (6, 7, 8), GEELEN
(13, 14), WILLEMSEN (12), Clinic Structure (17) and the Demo Tower clash fixture (4). It is the **only**
rejecting reason for WILLEMSEN (MHI 52.4, 499 where-rule findings relaxed) and the clash fixture; for the others
blocking findings reject as well. Displayed MHI and `min_score` are unchanged.

- **Q2 (owner):** for early-stage vendor exports, either set stage-specific `min_score` defaults through the
  existing stage policy (no code change, per project) or accept the rejection. Lead recommendation: accept it for
  now. A low MHI on WILLEMSEN reflects real gaps (missing quantities and materials), not exporter noise.

## Open items

- **Codex review (2026-11-21), fixed:** an EXPRESS rule that raises anything other than an assertion is now tagged
  `express_error` and never relaxed (it blocks as before C2). The HTML report now renders `schema_report_only`.
- **Q3 (owner):** a reviewer waiver (`accepted`) still removes a duplicate-GlobalId (UR1) finding from blocking, as
  for every other finding since waivers existed. L2 only exempts UR1 from the stage relaxation. Lead recommendation:
  keep waivers uniform.
- Quality page MHI badge "Blocked by critical findings" counts report-only critical findings; it describes the MHI,
  not the gate. Follow-up wording change, not C2.

- **Q1 (owner):** should schema-layer inverse and cardinality findings also be report-only at concept and design?
  Invalid GlobalIds and UR1 would stay blocking in any case, since they break issue tracking and BCF.
- **Defect (follow-up):** the conformance parser names GlobalId base64 violations `schema:On instance:`. The fix is
  in `src/axiom/conformance.py` (`_assertion`). It changes those findings' identity keys once, so earlier triage
  on them goes stale, like the `For instance:` fix in RESULTS-enterprise.

## Per revision

| Project | Model | Rev | Strict (unset/working) | Concept/design | Where-rule findings relaxed | Reasons still blocking |
|---|---|---|---|---|---|---|
| Autodesk Revit sample projects (IFC export) | Advanced Sample Project | 19 | rejected | rejected | 19 | blocking_findings, ids_not_evaluated |
| Autodesk Revit sample projects (IFC export) | Basic Sample House | 20 | rejected | rejected | 0 | blocking_findings, ids_not_evaluated |
| Chesapeake Bay Bridge-Tunnel (IFC4x3, 28 km) | Bridge-tunnel | 28 | undecided | undecided | 0 | ids_not_evaluated |
| Demo Tower | Clash MEP | 5 | undecided | undecided | 0 | ids_not_evaluated, required_checks_incomplete |
| Demo Tower | Clash structure | 4 | rejected | rejected | 0 | score_below_minimum, ids_not_evaluated, required_checks_incomplete |
| Demo Tower | Structure | 1 | undecided | undecided | 0 | ids_not_evaluated |
| Demo Tower | Structure | 2 | undecided | undecided | 0 | ids_not_evaluated |
| Demo Tower | Structure | 3 | undecided | undecided | 0 | ids_not_evaluated |
| European real buildings | Esplanades (architecture v18) | 26 | rejected | undecided | 2 | ids_not_evaluated |
| European real buildings | KIT Institute (Karlsruhe) | 25 | rejected | rejected | 12 | blocking_findings, required_checks_incomplete |
| European real buildings | Schependomlaan design model | 27 | rejected | rejected | 4 | blocking_findings, ids_not_evaluated, required_checks_incomplete |
| European real buildings | Vienna permit building (TU Wien) | 24 | rejected | rejected | 0 | blocking_findings, required_checks_incomplete |
| Medical-Dental Clinic (US Army ERDC, multi-discipline) | Architecture | 15 | rejected | rejected | 4 | blocking_findings, ids_not_evaluated |
| Medical-Dental Clinic (US Army ERDC, multi-discipline) | Architecture | 16 | rejected | rejected | 19 | blocking_findings, ids_not_evaluated |
| Medical-Dental Clinic (US Army ERDC, multi-discipline) | HVAC | 18 | rejected | rejected | 1 | blocking_findings, ids_not_evaluated |
| Medical-Dental Clinic (US Army ERDC, multi-discipline) | Structure | 17 | rejected | rejected | 1 | blocking_findings, score_below_minimum, ids_not_evaluated |
| Schependomlaan, Nijmegen (real housing project, 4D + subcontractors) | Design model (Synchro 4D, weekly as-planned) | 6 | rejected | rejected | 112 | blocking_findings, score_below_minimum, ids_not_evaluated |
| Schependomlaan, Nijmegen (real housing project, 4D + subcontractors) | Design model (Synchro 4D, weekly as-planned) | 7 | rejected | rejected | 135 | blocking_findings, score_below_minimum, ids_not_evaluated |
| Schependomlaan, Nijmegen (real housing project, 4D + subcontractors) | Design model (Synchro 4D, weekly as-planned) | 8 | rejected | rejected | 256 | blocking_findings, score_below_minimum, ids_not_evaluated |
| Schependomlaan, Nijmegen (real housing project, 4D + subcontractors) | Floor slabs (GEELEN) | 13 | rejected | rejected | 0 | blocking_findings, score_below_minimum, ids_not_evaluated, required_checks_incomplete |
| Schependomlaan, Nijmegen (real housing project, 4D + subcontractors) | Floor slabs (GEELEN) | 14 | rejected | rejected | 0 | blocking_findings, score_below_minimum, ids_not_evaluated |
| Schependomlaan, Nijmegen (real housing project, 4D + subcontractors) | Precast high-rise (WILLEMSEN) | 12 | rejected | rejected | 499 | score_below_minimum, ids_not_evaluated, required_checks_incomplete |
| Schependomlaan, Nijmegen (real housing project, 4D + subcontractors) | Steel (BERNTS) | 9 | rejected | undecided | 1 | ids_not_evaluated |
| Schependomlaan, Nijmegen (real housing project, 4D + subcontractors) | Structural (V&L) | 10 | rejected | rejected | 2 | blocking_findings, ids_not_evaluated, required_checks_incomplete |
| Schependomlaan, Nijmegen (real housing project, 4D + subcontractors) | Utilities (HB) | 11 | rejected | rejected | 2 | blocking_findings, ids_not_evaluated |
| buildingSMART Revit office (fire-rating revision) | Architecture | 21 | rejected | rejected | 62 | blocking_findings |
| buildingSMART Revit office (fire-rating revision) | Architecture | 22 | rejected | rejected | 62 | blocking_findings |
| buildingSMART Revit office (fire-rating revision) | Structure | 23 | rejected | undecided | 9 | required_checks_incomplete |
