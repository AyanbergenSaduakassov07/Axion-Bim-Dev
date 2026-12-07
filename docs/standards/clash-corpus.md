# Known-answer clash corpus (G-31)

The 26 synthetic IFC4 model pairs use fixed dimensions, placements and GlobalIds. Their expected results follow
from the geometry and compare ordered `(GlobalId A, GlobalId B)` pairs. The corpus calls the same detectors as
the service. Insulation is measured separately because the service applies it as part of hard clash detection.

## Cases

| Mode | Known answers |
| --- | --- |
| Hard, 10 mm tolerance | Hits for a 200 mm overlap, 11 mm penetration, full containment, rotated overlap, a pipe through a wall, a coincident copy with the same GlobalId in both models, and a duplicate box shifted 2 mm. No hits for 10 mm or 9 mm penetration, face contact, a 1 mm gap, a rotated near miss with overlapping bounding boxes, or a pipe beside a wall with a 5 mm gap. The beam with no Body is skipped and contributes no pair to the metrics. |
| Insulation, zero tolerance | Across a 20 mm bare gap, 30 mm of recorded pipe insulation clashes and 10 mm does not. A pipe with no thickness is unknown and has no hit across that gap. When the bare pipe penetrates the wall, the hit is reported as unknown with zero inflation. |
| Clearance, 50 mm threshold | A 40 mm gap, face contact and containment are hits. A 60 mm gap and a diagonal gap of about 56.6 mm are clear. |
| Zones | Inside the named maintenance `IfcSpace` is soft, crossing its boundary is hard, and outside yields no hit. |

## Results

| Mode | Cases | TP | FP | FN | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| hard | 14 | 7 | 0 | 0 | 1.0000 | 1.0000 |
| insulation | 4 | 2 | 0 | 0 | 1.0000 | 1.0000 |
| clearance | 5 | 3 | 0 | 0 | 1.0000 | 1.0000 |
| zones | 3 | 2 | 0 | 0 | 1.0000 | 1.0000 |
| Overall | 26 | 14 | 0 | 0 | 1.0000 | 1.0000 |

IfcOpenShell 0.9.0.post1's triangle BVH misses both duplicate cases. The shared hard-clash engine checks
near-matching bounds and solid geometry, then reports `coincident duplicate` with the smallest world-space
box overlap as the depth. The exact and shifted one-metre boxes report 1,000 mm and 998 mm, respectively.
The pytest aggregate requires 100% precision and recall across all 26 cases.

Run `uv run python -m scripts.clash_corpus_report` from the repository root. Add `--json PATH` to save the
metrics and the mismatched pairs.
