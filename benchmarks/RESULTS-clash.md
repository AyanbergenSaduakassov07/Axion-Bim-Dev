# P18 clash kernel benchmark

Python 3.12.13, IfcOpenShell 0.9.0.post1, Darwin arm64.
Hard clash tolerance is 0.010 m. Wall time includes tessellation and clash detection.

| Dataset | Engine | Elements | Scored pairs | TP | FP | FN | TN | Precision | Recall | Wall s |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Labelled corpus | ifcopenshell-tree | 21 | 8 | 3 | 0 | 0 | 5 | 1.000 | 1.000 | 0.0392 |
| Labelled corpus | aabb | 21 | 8 | 3 | 2 | 0 | 3 | 0.600 | 1.000 | 0.0143 |
| Grid | ifcopenshell-tree | 128 | 8,128 | 64 | 0 | 0 | 8,064 | 1.000 | 1.000 | 0.0500 |
| Grid | aabb | 128 | 8,128 | 64 | 0 | 0 | 8,064 | 1.000 | 1.000 | 0.0508 |
| Grid | ifcopenshell-tree | 1024 | 523,776 | 512 | 0 | 0 | 523,264 | 1.000 | 1.000 | 0.4074 |
| Grid | aabb | 1024 | 523,776 | 512 | 0 | 0 | 523,264 | 1.000 | 1.000 | 0.4119 |

The corpus times both structure–MEP comparisons and scores the eight hand-labelled pairs. The millimetre run uses the full MEP copy and contributes the `crossmodel_mm` label. The grid scores every unordered pair, with one known overlap per cell.

aabb false positives are `diagonal`, `lshape`.

The tree uses IfcOpenShell's reported protrusion or piercing distance and first witness point. Piercing depth depends on the tessellated edges. The native tree can miss coincident solids.

Reproduce with `uv run python -m benchmarks.clash` from the repository root.
