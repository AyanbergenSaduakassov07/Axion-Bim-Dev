# Plan: KZ norm coverage to the full register (2026-12-16)

Owner goal: every checkable Kazakhstan clause has a rule, and the audit module is as accurate and fast as it can be. CAD work is paused until this is done.

## Where we are
Register: 300 clauses. 237 are `ifc_geometry` or `ifc_property` (the "checkable" set). 65 have rules (63 checkable + 2 needs_input). Remaining checkable: 174 (149 geometry, 25 property). 63 clauses are `needs_input` or `not_model`.

## What "covered" means (no invented limits)
A clause is covered when it has one of:
1. **Check**: a deterministic rule that returns pass / fail / insufficient_data from IFC data (or from a declared `Axiom_KzNorm` property).
2. **Reference**: the clause is a definition or method with no pass/fail limit (area calculation methods, datums, "design brief decides"). The rule returns `not_evaluated` with the reason and the quote. It is counted separately from checks, never as a pass.
3. **Out of scope with reason**: needs a document the model cannot carry (curriculum, survey, other standard). Listed with the reason.
The public figure stays "N checks of 237"; references are shown as their own number. Nothing is claimed as verified that no rule ran.

## Buckets of the 174 (from docs/p25/w53, w54 skipped lists)
- A. ~25 definition or method clauses with no threshold (Annex A/Б area rules, datums, 3.1.1): bucket "Reference".
- B. ~45 measurable from IFC or declared properties: stairs (treads, risers, flights), guards, ramps edges, lift cabin and lobby dimensions, ceilings, headroom, accessible toilet cabins. Wave 6 to 8.
- C. ~60 need route or containment tracing (egress to outdoors, vestibules, smoke-free stairs, atrium, separate exits, corridor sections). Needs one shared **egress graph** built from IfcSpace, IfcDoor, IfcRelSpaceBoundary and stairs, with honest "unknown" where the model lacks links. Build once, then rules are small.
- D. ~25 need counts or classification (storey count, F5 categories, fire resistance classes, detector counts). Declared-property rules (`Axiom_KzNorm.*`), insufficient_data when undeclared.
- E. ~19 need site, roof or MEP data (curb ramps, roof drains, duct slope, planting substrate). Declared properties or out of scope with reason.

## Order
1. Wave 6 (B): stairs, guards, lifts. Codex worker, Opus review.
2. Egress graph module (C foundation), then wave 7, 8 on top of it. Main session designs, Codex implements bounded rules.
3. Wave 9 (D) declared-property rules.
4. Reference bucket (A) and out-of-scope list (E) as one change, with the register updated.
5. Performance track P (below), in parallel with a separate worktree.

## Track P: audit performance and accuracy
- Memory: `sixty5/arc.ifc` uses 4.6 GB in the norm step. Profile, then fix (stream elements, drop cached geometry, per-rule element filters).
- Findings flood: rules that report one insufficient_data per element on real exports (4.6.6 thresholds) get folded per rule with a count and the first N elements.
- Done-gate: corpus run of all 63 files within a memory and time budget, zero crashes, report in docs/p25.
- Open owner decision L1 (findings UI) stays untouched until the owner decides.

## CAD to BIM (later)
After the audit work: plan the CAD-to-structure workflow end to end (DXF and DWG, storeys, structural members, BIM output) as a written plan first, then execute. Slice 2c (storey names, heights, block units) was started and stopped; nothing of it is merged.
