"""Bake the landing hero: feature edges of a real federated IFC model plus its real clash points.

uv run python apps/landing/tools/hero_model.py ARC.ifc STR.ifc MEP.ifc CLASH_DB RUN_ID OUT.bin
Output (little endian): header JSON length u32, header JSON, then per discipline Int16 xyz segment pairs,
then clash points Int16 xyz. Coordinates are quantised over the model bounding box (header "box").
"""

import json
import logging
import multiprocessing
import sqlite3
import struct
import sys
from collections import defaultdict

import ifcopenshell
import ifcopenshell.geom
import numpy as np

log = logging.getLogger("hero")
SKIP = {
    "IfcReinforcingBar",
    "IfcFurnishingElement",
    "IfcFurniture",
    "IfcOpeningElement",
    "IfcSpace",
    "IfcAnnotation",
    "IfcFlowTerminal",
    "IfcSanitaryTerminal",
    "IfcVirtualElement",
    "IfcBuildingElementProxy",
}
FEATURE_COS = np.cos(np.radians(35))  # edges sharper than 35 deg; keeps cylinder ends, drops their facets
MIN_EDGE_M = {"arc": 0.05, "str": 0.15, "mep": 0.4}  # MEP fittings are mostly tiny facets; keep the runs
Q = 32000  # int16 quantisation range


def edges(verts: np.ndarray, faces: np.ndarray, min_len: float) -> np.ndarray:
    """Boundary and crease edges of one triangle mesh, as (n, 2, 3) segments."""
    tri = verts[faces]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    by_edge: dict[tuple[int, int], list[int]] = defaultdict(list)
    for f, (a, b, c) in enumerate(faces):
        for u, v in ((a, b), (b, c), (c, a)):
            by_edge[(min(u, v), max(u, v))].append(f)
    keep = [e for e, fs in by_edge.items() if len(fs) != 2 or np.dot(n[fs[0]], n[fs[1]]) < FEATURE_COS]
    seg = verts[np.array(keep, dtype=np.int64)] if keep else np.zeros((0, 2, 3))
    return seg[np.linalg.norm(seg[:, 0] - seg[:, 1], axis=1) > min_len]


def discipline_segments(path: str, min_len: float) -> np.ndarray:
    model = ifcopenshell.open(path)
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    it = ifcopenshell.geom.iterator(settings, model, multiprocessing.cpu_count())
    out = []
    if not it.initialize():
        raise RuntimeError(f"no geometry in {path}")
    while True:
        shape = it.get()
        if shape.type not in SKIP:
            g = shape.geometry
            v = np.asarray(g.verts, dtype=np.float64).reshape(-1, 3)
            f = np.asarray(g.faces, dtype=np.int64).reshape(-1, 3)
            if len(f):
                out.append(edges(v, f, min_len))
        if not it.next():
            break
    return np.concatenate(out) if out else np.zeros((0, 2, 3))


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    *ifcs, db, run_id, out = sys.argv[1:]
    segs = {
        name: discipline_segments(p, MIN_EDGE_M[name])
        for name, p in zip(("arc", "str", "mep"), ifcs, strict=True)
    }
    with sqlite3.connect(db) as conn:
        rows = conn.execute(
            "select x, y, z, a_ifc_class, b_ifc_class from clash_results where run_id = ?", (int(run_id),)
        ).fetchall()
    total = len(rows)
    clashes = np.array([r[:3] for r in rows if "IfcReinforcingBar" not in r[3:]], dtype=np.float64)
    beam_duct = sum(1 for r in rows if {r[3], r[4]} == {"IfcBeam", "IfcDuctSegment"})
    pts = np.concatenate([s.reshape(-1, 3) for s in segs.values()])
    lo, hi = pts.min(0), pts.max(0)
    q = lambda a: np.round((a - lo) / (hi - lo).max() * 2 * Q - Q).astype("<i2")  # noqa: E731 - uniform scale
    header = {
        "box": [lo.tolist(), hi.tolist()],
        "counts": {k: len(v) for k, v in segs.items()},
        "clash_points": len(clashes),
        "clashes_total": total,
        "beam_duct": beam_duct,
    }
    blob = json.dumps(header).encode()
    with open(out, "wb") as fh:
        fh.write(struct.pack("<I", len(blob)) + blob)
        for v in segs.values():
            fh.write(q(v.reshape(-1, 3)).tobytes())
        fh.write(q(clashes).tobytes())
    log.info("%s", header)


if __name__ == "__main__":
    main()
