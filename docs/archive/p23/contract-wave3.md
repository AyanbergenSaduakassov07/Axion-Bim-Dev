# P23 wave 3 contract — clash depth, beam limits, BCF import (frozen 2026-11-30)

Same rules as [wave 1](contract.md): one worktree per task, owned files only, known-answer tests, green CI, lead merges.
Source: [expert panel](../assessment/2026-11-30-expert-panel.md) EX-15, EX-16, EX-18 and EX-20.
Base: `main` after wave 2 (T5 provenance and certificate `sources`, T6 packs, T7 stage, T8 georef).

## T10 — Q7 clash depth (Claude) — merged e43c830; item 4 deferred, `approved` flag kept beside issue state

Owns: `src/axiom/clash/**`, `src/axiom/services/clash.py`, the clash part of `api/schemas.py`, `apps/web/src/pages/ClashPanel.tsx`, tests.

Behaviour:

1. **Clash inside one model** (EX-15).
   - A clash run may take a single model and two class or system selections, for example `IfcDuctSegment` against `IfcBeam`.
   - Pairs of an element with itself, and pairs inside one aggregate, are excluded.
2. **Clearance** (EX-15).
   - Raise `MAX_CLEARANCE_M` from 0.5 to 2.0 m, so maintenance zones fit. Keep it a named constant.
   - Hard-clash tolerance stays at 0–0.5 m.
3. **Insulation** (EX-15).
   - When an element carries `Pset_*Common.InsulationThickness` or an `IfcCovering` of type INSULATION nests on it, its shape is inflated by that thickness.
   - The result records `inflated_by_m`.
   - With no data, there is no inflation and the clash is marked `insulation: unknown`.
4. **Spaces as zones** (EX-15). `IfcSpace` can be picked as a clearance zone: an element inside a space is a soft clash, an element crossing its boundary is a hard clash.
5. **Workflow** (EX-20).
   - A clash group can be turned into an issue through the existing issues workflow (`services/issues.py`), which carries assignee, due date and state.
   - A new clash status replaces the `approved`-only flag.
   - This needs one migration, if the issue table lacks a clash link.
6. **Gate.**
   - A known-answer fixture per behaviour (synthetic ifcopenshell boxes).
   - On the Schependomlaan pair from the corpus, the clash count and run time are reported before and after.

## T11 — Q8 beam check limits (Claude) — merged c1fb6ef

Owns: `src/axiom/beam_analysis.py`, `src/axiom/beam_inputs.py`, the beam API route and schema part, the beam panel in `AnalysisPanel.tsx`, tests.

Behaviour (EX-16):

1. **Stresses.**
   - Add bending stress σ = M / W, with W about the bending axis taken from section dimensions.
   - Add shear τ = V·Q/(I·b) for rectangular sections, or V/A_web for I sections.
2. **Second moment of area.** Replace `max(Ix, Iy)` with the second moment about the axis that carries the load. The beam's local placement gives that axis; when it is unknown, the result is `insufficient_data`, never the stronger axis.
3. **Deflection limit.**
   - Report δ against L/250 as a ratio.
   - Label the limit "assumed L/250 (common default; set by the project)".
   - The limit cannot be cited until the KZ/EN text is in hand, so its source is `pending_source`.
4. **Load combinations.**
   - Accept explicit ULS/SLS factors as inputs.
   - The default is none: the user states the loads, and the panel says so.
5. **Label.**
   - Every output names its assumptions: simply supported, uniform load, linear elastic, and the material E and f_y with their source.
   - The panel and the CLI show "engineering aid, not a code check" until an engineer signs off.
6. **Gate.**
   - Known-answer tests against hand calculations, for one rectangular and one I section.
   - Engineer review is the owner's gate.

## T12 — S3 BCF import (Claude) — merged 8cd47f9; element links stored as history rows, no migration

Owns: `src/axiom/report/bcf_import.py` (new), a BCF upload API route, issue mapping in `services/issues.py`, tests, plus an upload control on the issues page.

Behaviour (EX-18):

1. Import BCF 2.1 and 3.0 zip files (`markup.bcf` and `viewpoint.bcfv`):
   - topics map to issues;
   - comments map to the issue history;
   - component GUIDs link the issue to elements by GlobalId.
2. A topic whose GUID matches an issue Axiom exported updates that issue instead of creating a new one.
3. Unknown GUIDs are kept and reported as `unmatched`, never dropped.
4. **Gate.** A round trip: export from Axiom, edit the status and add a comment, re-import; the issue state and comment survive. Fixtures come from the BCF-XML repository examples, after checking their licence; otherwise they are hand-written.

## T13 — S3 COBie export (Codex, added 2026-11-30) — merged dfa1e76; lead fix 0d78f47 flags empty Contact/Facility/Floor

Owns: `src/axiom/report/cobie.py` (new), `src/axiom/api/cobie.py` (new) + one `include_router` line, the `axiom cobie` CLI command, `tests/test_cobie.py`, the auth route table entry.

1. COBie 2.4 sheets Contact, Facility, Floor, Space, Zone, Type, Component, System from the IFC model; missing required cells are "n/a" and counted per sheet (the check).
2. Output a zip of CSV per sheet plus `summary.json`; xlsx waits for an approved dependency (openpyxl).
3. Gate: known-answer synthetic model with exact row counts and links.

## T15 — COBie xlsx (Codex, added 2026-11-30) — merged b7c5484; lead fix a3e2c34 strips XML-illegal control characters

Owns: `report/cobie.py` xlsx writer, `--format` on `axiom cobie`, `format` query on the COBie route, `tests/test_cobie.py`. openpyxl added on main (94488ee). Cells are values, never formulas.

## T16 — beam bending-axis diagnosis (Claude, added 2026-11-30) — merged f46e3e4; no placement bug, the 96 are polygon profiles rolled exactly 45°, now solved by the Mohr transform

Owns: `beam_inputs.py` placement/axis code, beam tests. Diagnose the 96 Revit STR beams with an unknown axis; fix missed transforms or exact 90° rolls only; tolerance changes go to the owner.

## Open for the owner

Status 2026-11-30: T10–T16 merged. Revit STR beam check end to end: 0 → 304 of 370 done (36 no section, 30 not horizontal). Lead decided (owner away): clear-web shear area, polygon section properties, openpyxl for COBie xlsx.

Decisions marked for later:

- T6: KZ pack `stages: [design, working]` was chosen by the worker; no source defines it.
- T10: should issue state replace the clash `approved` flag (needs a migration and a rule for existing approvals)?
- T10 item 4 (spaces as zones): bounding box or true containment?
- T11 (T14, decided 2026-11-30): `IfcArbitraryClosedProfileDef` / `WithVoids` with straight polyline or `IfcIndexedPolyCurve` outlines are supported (polygon formulas; I about the placement-horizontal axis, W = I / far fibre). Arcs are `insufficient_data` ("curved profile segments not supported"); shear is not computed ("shear for arbitrary sections not computed").
- T11 (T14, decided 2026-11-30): I-section shear area is the clear web height, tw·(d−2tf).
- T11: engineer review before the "engineering aid" label can be lifted.

- T11: confirm whether the beam check stays in scope at all (plan critique #9, scope spread). If not, label it a demo everywhere and close Q8.
- T16: rotated and arbitrary sections have no shear check (no width function); acceptable for an engineering aid?
- T16: off-axis rolled parametric profiles (IfcRectangleProfileDef, IfcIShapeProfileDef) stay insufficient_data; add if real models need them.
- T14: circular hollow sections stored as polylines understate I by ~3% (faceting; σ 444 vs 430 MPa hand-calc on CHS 88.9×5).
- T12: imported BCF element links are history rows; a proper issue–element table needs a migration.
