# Known-answer clash corpus (G-31)

The 38 synthetic IFC4 model pairs use fixed dimensions, placements and GlobalIds. Their expected results follow
from the geometry and compare ordered `(GlobalId A, GlobalId B)` pairs. The corpus calls the same detectors as
the service. Insulation is measured separately because the service applies it as part of hard clash detection.

## Cases

| Mode | Known answers |
| --- | --- |
| Hard, 10 mm tolerance | Hits for a 200 mm overlap, 11 mm penetration, full containment, rotated overlap, a pipe through a wall, a coincident copy with the same GlobalId in both models, and a duplicate box shifted 2 mm. The extruded and triangulated L-prisms match at coincidence and with a 1.5 mm shift. An L-prism paired with its mirror, an equal-volume T-prism, or a 180° rotation is a hit but never a `coincident duplicate`: the profiles share the stem with coplanar faces. Faceted round members 3 m tall are hits: a 16-gon against a 64-gon (triangulated or extruded, aligned or rotated by half a facet), a 12-gon against a 48-gon pipe, a 64-gon of radius 200 mm inside one of radius 210 mm with shared caps, and a square inscribed in the round. A block whose bounds nest inside an L-prism but which sits in the empty corner has no hit. Other non-hits cover 10 mm or 9 mm penetration, face contact, a 1 mm gap, a rotated near miss with overlapping bounding boxes, and a pipe beside a wall with a 5 mm gap. The beam with no Body is skipped and contributes no pair to the metrics. |
| Insulation, zero tolerance | Across a 20 mm bare gap, 30 mm of recorded pipe insulation clashes and 10 mm does not. A pipe with no thickness is unknown and has no hit across that gap. When the bare pipe penetrates the wall, the hit is reported as unknown with zero inflation. |
| Clearance, 50 mm threshold | A 40 mm gap, face contact and containment are hits. A 60 mm gap and a diagonal gap of about 56.6 mm are clear. |
| Zones | Inside the named maintenance `IfcSpace` is soft, crossing its boundary is hard, and outside yields no hit. |

## Results

| Mode | Cases | TP | FP | FN | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| hard | 26 | 18 | 0 | 0 | 1.0000 | 1.0000 |
| insulation | 4 | 2 | 0 | 0 | 1.0000 | 1.0000 |
| clearance | 5 | 3 | 0 | 0 | 1.0000 | 1.0000 |
| zones | 3 | 2 | 0 | 0 | 1.0000 | 1.0000 |
| Overall | 38 | 25 | 0 | 0 | 1.0000 | 1.0000 |

IfcOpenShell 0.9.0.post1's triangle BVH misses the four duplicate cases at the 10 mm threshold. After checking
near-matching bounds, the engine compares volume, surface area, centroid and second moments for closed
non-box meshes. The `coincident duplicate` depth is the smallest world-space bounding-box overlap. The exact
and shifted one-metre boxes report 1,000 mm and 998 mm, respectively. Curved surfaces meshed at different chord
tolerances fall outside the invariant tolerances and are not duplicates.

The BVH also misses solids that nest with shared caps or faces, because no triangles cross. When one solid's
bounds lie within the other's (2 mm slack) and the tree found no hit, the engine ray-casts each solid's
centroid against both closed meshes. A centroid inside both proves overlap; the hit carries reason
`nested solid` and the smallest bounding-box overlap as depth, which can exceed the true penetration. A solid
whose centroid lies outside itself (a U-shape) is not sampled further. The pytest aggregate requires 100%
precision and recall across all 38 cases.

Run `uv run python -m scripts.clash_corpus_report` from the repository root. Add `--json PATH` to save the
metrics and the mismatched pairs.
