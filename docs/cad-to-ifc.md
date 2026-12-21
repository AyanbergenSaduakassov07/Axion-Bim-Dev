# CAD to IFC (early, frozen)

> **Frozen:** CAD-to-BIM is moving to a separate product (bug fixes only in Axiom until then). See [CAD-to-BIM product plan](cad-to-bim-product-plan.md).

`axiom cad-to-ifc plan.dxf out.ifc [--unit-scale 0.001]` derives a concept IFC4 model from a 2D DXF floor plan. The result is a starting point for review, not an authored model: it is marked unverified in the project description.

## What is read

| Drawing content | Becomes |
|---|---|
| Closed LWPOLYLINE on a layer named like `wall`, `стен`, `A-WALL`: a thin true rectangle (aspect at least 3, thickness 0.05 to 1.5 m) | IfcWall (centre-line plus thickness) |
| Parallel LINE pairs on a wall layer (up to 1° apart, 0.05 to 0.6 m apart, at least 0.5 m overlap) | IfcWall; a face may pair with several partners (door gaps, T-junctions) |
| Closed LWPOLYLINE on a layer named like `room`, `space`, `помещ`, `A-AREA` | IfcSpace; TEXT or MTEXT on a room layer inside it becomes the name |
| INSERT blocks on door or window layers (`door`, `дверь`, `window`, `окно`, `A-GLAZ`) within 0.5 m of a wall | IfcDoor or IfcWindow in an IfcOpeningElement, placed by the block's real extent |

Layers containing `demo`, `exist`, `exst` or `снос` are ignored, as are switched-off and frozen layers.

## What it will not guess

- **Units** come from `$INSUNITS` (inch, foot, mm, cm, m, km, dm). Anything else, or "unspecified", stops with an error until you pass `--unit-scale` (metres per drawing unit).
- A plan wider than 300 m stops with "check the drawing units".
- Arcs, splines, hatches, non-rectangular wall outlines, openings that do not fit in a wall, overlapping openings and room outlines that wrap other rooms are skipped, and every skip is listed as a warning.
- **Storeys** come only from layer names: `A-WALL-L2`, `ROOM_LEVEL03`, `WALL-2F`, `Стены 2 этаж`. Entities are grouped by that number, lowest first, one IfcBuildingStorey each (all of height `storey_height`, since DXF has no elevations). Unmarked wall/opening layers alongside several storeys are refused with `CadPlanError`; unmarked room labels are matched to rooms on every storey; a single marker next to unmarked layers is read as one storey with a warning. Nothing is inferred from geometry.
- MINSERT arrays of door/window blocks place every copy.
- The model is moved so its lower-left corner is the origin; the original offset is kept in the project description.

## Not done yet

Storeys from separate files or from geometry, block-level units, per-storey heights, DWG input (needs an external converter), PDF plans.
