"""Read a 2D DXF floor plan into walls and rooms (metres). Units are never guessed."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from ezdxf.entities import DXFEntity
from ezdxf.path import make_path

log = logging.getLogger(__name__)

# $INSUNITS code -> metres per drawing unit (0 = unspecified).
INSUNITS_TO_M = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0, 7: 1000.0, 14: 0.1}
WALL_HINTS = ("wall", "стен", "a-wall")
ROOM_HINTS = ("room", "space", "помещ", "a-area")
EXCLUDED_HINTS = ("demo", "exist", "exst", "снос")  # not part of the new build
MIN_WALL_ASPECT = 3.0
WALL_THICKNESS_M = (0.05, 1.5)  # the authoring API's own limits
ARC_TOLERANCE_M = 0.01
RIGHT_ANGLE_TOL = 0.02  # |cos| of a corner
SIDE_TOL = 0.01  # relative difference of opposite sides
TEXT_KINDS = ("TEXT", "MTEXT")
Point = tuple[float, float]


class CadPlanError(ValueError):
    """The drawing cannot be read without guessing."""


@dataclass(frozen=True)
class CadWall:
    start: Point
    end: Point
    thickness: float


@dataclass(frozen=True)
class CadSpace:
    points: tuple[Point, ...]
    label: str | None


@dataclass(frozen=True)
class CadPlan:
    walls: tuple[CadWall, ...]
    spaces: tuple[CadSpace, ...]
    unit_scale_used: float
    warnings: tuple[str, ...] = field(default_factory=tuple)


def _layer_kind(layer: str) -> str | None:
    low = layer.lower()
    if any(h in low for h in EXCLUDED_HINTS):
        return None
    if any(h in low for h in WALL_HINTS):
        return "wall"
    if any(h in low for h in ROOM_HINTS):
        return "space"
    return None


def _scale(doc: ezdxf.document.Drawing, override: float | None) -> float:
    if override is not None:
        if not math.isfinite(override) or override <= 0:
            raise CadPlanError("unit_scale must be a positive, finite number")
        return override
    code = int(doc.header.get("$INSUNITS", 0))
    scale = INSUNITS_TO_M.get(code)
    if scale is None:
        why = "unspecified" if code == 0 else f"code {code} is not supported"
        raise CadPlanError(f"drawing units {why}: pass unit_scale (metres per drawing unit)")
    return scale


def _clean(pts: list[Point]) -> list[Point]:
    """Drop a repeated closing point and consecutive duplicates."""
    out = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > 1e-9]
    if len(out) > 1 and math.dist(out[0], out[-1]) <= 1e-9:
        out.pop()
    return out


def _wall_from_outline(pts: list[Point]) -> CadWall | None:
    """A thin true rectangle becomes a centre-line plus thickness; anything else is not a wall."""
    if len(pts) != 4:
        return None
    edges = [math.dist(pts[i], pts[(i + 1) % 4]) for i in range(4)]
    if min(edges) <= 0:
        return None
    for i in range(4):  # square corners
        a, b = pts[i], pts[(i + 1) % 4]
        c = pts[(i + 2) % 4]
        dot = (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1])
        if abs(dot) / (edges[i] * edges[(i + 1) % 4]) > RIGHT_ANGLE_TOL:
            return None
    if any(abs(edges[i] - edges[i + 2]) > SIDE_TOL * max(edges) for i in (0, 1)):
        return None
    long_pair = (0, 2) if edges[0] >= edges[1] else (1, 3)
    short_pair = tuple(i for i in range(4) if i not in long_pair)
    length, thickness = edges[long_pair[0]], edges[short_pair[0]]
    if length / thickness < MIN_WALL_ASPECT:
        return None
    a, b = short_pair
    mid = lambda i: (  # noqa: E731
        (pts[i][0] + pts[(i + 1) % 4][0]) / 2,
        (pts[i][1] + pts[(i + 1) % 4][1]) / 2,
    )
    return CadWall(mid(a), mid(b), thickness)


def _polygon(e: DXFEntity, scale: float) -> list[Point] | None:
    """World-coordinate vertices in metres of a closed LWPOLYLINE (arcs flattened), else None."""
    pts = list(e.get_points("xyb"))
    closed = e.closed or (len(pts) > 2 and math.dist(pts[0][:2], pts[-1][:2]) < 1e-9)
    if not closed:
        return None
    if any(abs(p[2]) > 1e-9 for p in pts):
        pts_w = [(v.x, v.y) for v in make_path(e).flattening(ARC_TOLERANCE_M / scale)]
    else:
        pts_w = [(v.x, v.y) for v in e.ocs().points_to_wcs([(p[0], p[1], e.dxf.elevation) for p in pts])]
    return _clean([(x * scale, y * scale) for x, y in pts_w])


def _text(e: DXFEntity) -> str:
    return (e.dxf.text if e.dxftype() == "TEXT" else e.plain_text()).strip()


def _labels(entities: list[DXFEntity], scale: float) -> list[tuple[Point, str]]:
    """Text on room layers only (door tags, areas and dimensions live elsewhere)."""
    out = []
    for e in entities:
        if e.dxftype() in TEXT_KINDS and _layer_kind(e.dxf.layer) == "space" and (text := _text(e)):
            v = e.ocs().to_wcs(e.dxf.insert)
            out.append(((v.x * scale, v.y * scale), text))
    return out


def _inside(point: Point, poly: list[Point]) -> bool:
    x, y = point
    hit = False
    for i, (x1, y1) in enumerate(poly):
        x2, y2 = poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def _area(poly: list[Point]) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1], strict=True))) / 2


def _drop_zones(polys: list[list[Point]], warnings: list[str]) -> list[int]:
    """Indices to keep: a polygon that wraps another is a zone, not a room (no double-counted area)."""
    keep = []
    for i, outer in enumerate(polys):
        wraps = any(
            j != i and _area(inner) < _area(outer) and all(_inside(p, outer) for p in inner)
            for j, inner in enumerate(polys)
        )
        if wraps:
            warnings.append(
                f"room outline of {_area(outer):.1f} m2 wraps other rooms: treated as a zone, skipped"
            )
        else:
            keep.append(i)
    return keep


def _skip_reason(e: DXFEntity, layer_off: bool) -> str | None:
    kind = e.dxftype()
    if kind in TEXT_KINDS:
        return None
    if layer_off:
        return f"{kind} on switched-off layer {e.dxf.layer}"
    return f"unsupported entity: {kind} on layer {e.dxf.layer}"


def read_dxf_plan(path: Path, unit_scale: float | None = None) -> CadPlan:
    """Walls and rooms from closed polylines on wall/room layers, in metres."""
    try:
        doc = ezdxf.readfile(path)
    except (OSError, ezdxf.DXFError) as exc:
        raise CadPlanError(f"{Path(path).name} is not a readable DXF file: {exc}") from exc
    scale = _scale(doc, unit_scale)
    msp = list(doc.modelspace())
    labels = _labels(msp, scale)
    walls: list[CadWall] = []
    rooms: list[list[Point]] = []
    warnings: list[str] = []
    skipped: set[str] = set()
    for e in msp:
        kind = _layer_kind(e.dxf.layer)
        if kind is None:
            continue
        layer = doc.layers.get(e.dxf.layer) if e.dxf.layer in doc.layers else None
        off = layer is not None and (layer.is_off() or layer.is_frozen())
        pts = None if e.dxftype() != "LWPOLYLINE" or off else _polygon(e, scale)
        if pts is None:
            if (reason := _skip_reason(e, off)) is not None:
                skipped.add(reason)
            continue
        if kind == "space":
            rooms.append(pts)
        elif (wall := _wall_from_outline(pts)) is None or not (
            WALL_THICKNESS_M[0] <= wall.thickness <= WALL_THICKNESS_M[1]
        ):
            warnings.append(
                f"wall outline on layer {e.dxf.layer} is not a thin rectangle of plausible thickness: skipped"
            )
        else:
            walls.append(wall)
    warnings += sorted(skipped)
    spaces = []
    for i in _drop_zones(rooms, warnings):
        names = [t for p, t in labels if _inside(p, rooms[i])]
        if len(names) > 1:
            warnings.append(f"room has {len(names)} labels ({', '.join(names)}): used the first")
        spaces.append(CadSpace(tuple(rooms[i]), names[0] if names else None))
    for w in warnings:
        log.warning(w)
    return CadPlan(tuple(walls), tuple(spaces), scale, tuple(warnings))
