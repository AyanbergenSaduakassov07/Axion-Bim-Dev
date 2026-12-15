"""Read a 2D DXF floor plan into walls and rooms (metres). Units are never guessed."""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import ezdxf
from ezdxf import bbox, transform
from ezdxf.entities import DXFEntity, Insert, Line
from ezdxf.math import Matrix44, Vec2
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
MAX_LINES = 2000
MAX_INSERTS = 2000  # copies, counting MINSERT arrays
LINE_ANGLE_TOL = math.sin(math.radians(1))
LINE_THICKNESS_M = (0.05, 0.6)
MIN_LINE_OVERLAP_M = 0.5
OPENING_HOST_DISTANCE_M = 0.5
OPENING_WIDTH_M = (0.3, 6.0)  # the authoring API's own limits
MAX_OPENING_M = OPENING_WIDTH_M[1]
OPENING_FIT_TOL_M = 0.02
OPENING_FALLBACK_WIDTH_M = {"door": 0.9, "window": 1.2}
Point = tuple[float, float]
MAX_LEVELS = 60
# A storey marker inside a layer name: A-WALL-L2, WALL_LEVEL03, ROOM-2F, "2 этаж", "этаж 2".
_LEVEL_PATTERNS = tuple(
    re.compile(p)
    for p in (
        r"(?<![a-z0-9])(?:lvl|level|fl|flr|floor)[-_ .]?0*(\d{1,2})(?![a-z0-9])",
        r"(?<![a-z0-9])l0*(\d{1,2})(?![a-z0-9])",
        r"(?<![a-z0-9])0*(\d{1,2})[-_ .]?(?:f|fl|floor|этаж|эт)(?![a-zа-я0-9])",
        r"(?:этаж|эт)[-_ .]?0*(\d{1,2})(?![a-zа-я0-9])",
    )
)
OpeningKind = Literal["door", "window"]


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
class CadOpening:
    kind: OpeningKind
    wall_index: int
    offset_along_wall: float
    width: float


@dataclass(frozen=True)
class CadPlan:
    walls: tuple[CadWall, ...]
    spaces: tuple[CadSpace, ...]
    unit_scale_used: float
    warnings: tuple[str, ...] = field(default_factory=tuple)
    openings: tuple[CadOpening, ...] = ()


@dataclass(frozen=True)
class _WallFace:
    start: Vec2
    axis: Vec2
    length: float


def _layer_kind(layer: str) -> str | None:
    low = layer.lower()
    if any(h in low for h in EXCLUDED_HINTS):
        return None
    if any(h in low for h in WALL_HINTS):
        return "wall"
    if any(h in low for h in ROOM_HINTS):
        return "space"
    return None


def _layer_level(layer: str) -> int | None:
    """Storey number named in a layer, or None. Never inferred from geometry."""
    low = layer.lower()
    for pattern in _LEVEL_PATTERNS:
        if m := pattern.search(low):
            return int(m.group(1))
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


def _line_face(line: Line, scale: float) -> _WallFace | None:
    start = Vec2(line.dxf.start) * scale
    delta = Vec2(line.dxf.end) * scale - start
    length = delta.magnitude
    if not math.isfinite(length) or length < MIN_LINE_OVERLAP_M:
        return None
    return _WallFace(start, delta / length, length)


def _wall_from_pair(first: _WallFace, second: _WallFace) -> tuple[float, CadWall] | None:
    if abs(first.axis.det(second.axis)) > LINE_ANGLE_TOL + 1e-12:
        return None
    relative = second.start - first.start
    x0 = relative.dot(first.axis)
    dx = second.length * second.axis.dot(first.axis)
    x1 = x0 + dx
    start, end = max(0.0, min(x0, x1)), min(first.length, max(x0, x1))
    overlap = end - start
    if overlap < MIN_LINE_OVERLAP_M - 1e-9:
        return None

    y0 = first.axis.det(relative)
    slope = first.axis.det(second.axis) * second.length / dx
    start_gap, end_gap = y0 + (start - x0) * slope, y0 + (end - x0) * slope
    thickness = round(abs((start_gap + end_gap) / 2), 9)
    if start_gap * end_gap <= 0 or not LINE_THICKNESS_M[0] <= thickness <= LINE_THICKNESS_M[1]:
        return None
    normal = first.axis.orthogonal()
    a = first.start + first.axis * start + normal * (start_gap / 2)
    b = first.start + first.axis * end + normal * (end_gap / 2)
    return overlap, CadWall((a.x, a.y), (b.x, b.y), thickness)


def _span(face: _WallFace, p: Vec2, q: Vec2) -> tuple[float, float]:
    t = sorted(((p - face.start).dot(face.axis), (q - face.start).dot(face.axis)))
    return t[0], t[1]


def _is_free(taken: list[tuple[float, float]], new: tuple[float, float]) -> bool:
    return all(min(e, new[1]) - max(s, new[0]) <= 0.01 for s, e in taken)


def _pair_lines(lines: list[Line], scale: float, skipped: set[str]) -> list[CadWall]:
    """Longest overlaps first; a face may take several partners (door gaps, T-junctions)."""
    faces = [_line_face(line, scale) for line in lines]
    found = []
    for i, first in enumerate(faces):
        for j in range(i + 1, len(faces)):
            second = faces[j]
            if first is None or second is None or (pair := _wall_from_pair(first, second)) is None:
                continue
            found.append((-pair[0], pair[1].thickness, i, j, pair[1]))
    taken: dict[int, list[tuple[float, float]]] = {}
    walls = []
    for _, _, i, j, wall in sorted(found, key=lambda c: c[:4]):
        a, b = Vec2(wall.start), Vec2(wall.end)
        span_i, span_j = _span(faces[i], a, b), _span(faces[j], a, b)  # type: ignore[arg-type]
        if _is_free(taken.get(i, []), span_i) and _is_free(taken.get(j, []), span_j):
            taken.setdefault(i, []).append(span_i)
            taken.setdefault(j, []).append(span_j)
            walls.append(wall)
    for i, line in enumerate(lines):
        face = faces[i]
        if i not in taken:
            skipped.add(f"unsupported entity: LINE on layer {line.dxf.layer}")
        elif face and face.length - sum(e - s for s, e in taken[i]) >= MIN_LINE_OVERLAP_M:
            skipped.add(f"part of a LINE on layer {line.dxf.layer} has no partner face: not a wall")
    return walls


def _opening_kind(layer: str) -> OpeningKind | None:
    name = layer.lower()
    if any(h in name for h in EXCLUDED_HINTS):
        return None
    if any(h in name for h in ("door", "дверь")):
        return "door"
    if any(h in name for h in ("window", "окно", "a-glaz")):
        return "window"
    return None


def _axis(wall: CadWall) -> tuple[Vec2, Vec2, float]:
    start = Vec2(wall.start)
    delta = Vec2(wall.end) - start
    return start, delta / delta.magnitude, delta.magnitude


def _nearest_wall(point: Vec2, walls: list[CadWall]) -> tuple[int, float] | None:
    best = None
    best_distance = OPENING_HOST_DISTANCE_M
    for i, wall in enumerate(walls):
        start, axis, length = _axis(wall)
        offset = max(0.0, min((point - start).dot(axis), length))
        distance = (point - (start + axis * offset)).magnitude
        if distance < best_distance or (best is None and distance == best_distance):
            best, best_distance = (i, offset), distance
    return best


def _bridge_gap(walls: list[CadWall], point: Vec2) -> None:
    """CAD breaks wall faces at a door: join two collinear, equally thick walls whose gap holds the point."""
    for i, a in enumerate(walls):
        a0, ax, a_len = _axis(a)
        for j, b in enumerate(walls):
            if j == i or abs(a.thickness - b.thickness) > 0.001:
                continue
            ends = [(Vec2(b.start) - a0).dot(ax), (Vec2(b.end) - a0).dot(ax)]
            off_line = max(abs(ax.det(Vec2(q) - a0)) for q in (b.start, b.end))
            gap = min(ends) - a_len
            here = (point - a0).dot(ax)
            if off_line < 0.01 and 0 < gap <= MAX_OPENING_M and a_len - 0.5 <= here <= min(ends) + 0.5:
                far = Vec2(b.start) if ends[0] > ends[1] else Vec2(b.end)
                walls[i] = CadWall(a.start, (far.x, far.y), a.thickness)
                del walls[j]
                return


def _block_span(insert: Insert, wall: CadWall, scale: float) -> tuple[float, float] | None:
    """Start and end of the inserted geometry along the wall, in metres from the wall start."""
    start, axis, _ = _axis(wall)
    try:  # rotating about the origin makes x the distance along the wall direction
        _, aligned = transform.copies([insert], Matrix44.z_rotate(-math.atan2(axis.y, axis.x)))
        box = bbox.extents(aligned)
    except (ezdxf.DXFError, ValueError, RecursionError):
        return None
    if not box.has_data:
        return None
    lo, hi = box.extmin.x * scale - start.dot(axis), box.extmax.x * scale - start.dot(axis)
    return (lo, hi) if math.isfinite(lo) and math.isfinite(hi) and hi - lo > 1e-9 else None


def _opening_from_insert(
    insert: Insert, kind: OpeningKind, walls: list[CadWall], scale: float, warnings: list[str]
) -> CadOpening | None:
    point = Vec2(insert.ocs().to_wcs(insert.dxf.insert)) * scale
    label = f"{kind} block {insert.dxf.name} on layer {insert.dxf.layer}"
    _bridge_gap(walls, point)
    host = _nearest_wall(point, walls)
    if host is None:
        warnings.append(f"{label}: no wall within {OPENING_HOST_DISTANCE_M} m of insert point, skipped")
        return None
    i, offset = host
    length = _axis(walls[i])[2]
    span = _block_span(insert, walls[i], scale)
    if span is None:
        width = OPENING_FALLBACK_WIDTH_M[kind]
        warnings.append(f"{label}: block width unavailable, used {width} m")
        span = (offset - width / 2, offset + width / 2)
    lo, hi = span
    if not OPENING_WIDTH_M[0] <= hi - lo <= OPENING_WIDTH_M[1]:
        warnings.append(
            f"{label}: width {hi - lo:.2f} m is outside {OPENING_WIDTH_M[0]}..{OPENING_WIDTH_M[1]} m, skipped"
        )
        return None
    if lo < -OPENING_FIT_TOL_M or hi > length + OPENING_FIT_TOL_M:
        warnings.append(f"{label}: does not fit inside its host wall, skipped")
        return None
    lo = max(0.0, lo)
    return CadOpening(kind, i, lo, min(hi, length) - lo)


def _place_openings(
    inserts: list[tuple[Insert, OpeningKind]], walls: list[CadWall], scale: float, warnings: list[str]
) -> list[CadOpening]:
    placed: list[CadOpening] = []
    for insert, kind in inserts:
        opening = _opening_from_insert(insert, kind, walls, scale, warnings)
        if opening is None:
            continue
        end = opening.offset_along_wall + opening.width
        if any(
            o.wall_index == opening.wall_index
            and min(end, o.offset_along_wall + o.width) - max(opening.offset_along_wall, o.offset_along_wall)
            > 0.01
            for o in placed
        ):
            warnings.append(f"{kind} block {insert.dxf.name}: overlaps another opening, skipped")
            continue
        placed.append(opening)
    return placed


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


def _read_entities(
    doc: ezdxf.document.Drawing, msp: list[DXFEntity], scale: float, warnings: list[str]
) -> tuple[list[CadWall], list[list[Point]], list[CadOpening]]:
    walls: list[CadWall] = []
    rooms: list[list[Point]] = []
    lines: list[Line] = []
    inserts: list[tuple[Insert, OpeningKind]] = []
    skipped: set[str] = set()
    for e in msp:
        kind = _layer_kind(e.dxf.layer)
        opening_kind = _opening_kind(e.dxf.layer) if isinstance(e, Insert) else None
        if kind is None and opening_kind is None:
            continue
        layer = doc.layers.get(e.dxf.layer) if e.dxf.layer in doc.layers else None
        off = layer is not None and (layer.is_off() or layer.is_frozen())
        if not off and kind == "wall" and isinstance(e, Line):
            lines.append(e)
            continue
        if not off and opening_kind is not None and isinstance(e, Insert):
            inserts.extend(
                (v, opening_kind)
                for v in (e.multi_insert() if e.dxf.row_count * e.dxf.column_count > 1 else (e,))
            )
            continue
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
    walls.extend(_pair_lines(lines, scale, skipped))
    warnings += sorted(skipped)
    openings = _place_openings(inserts, walls, scale, warnings)
    return walls, rooms, openings


def _plan_for(
    doc: ezdxf.document.Drawing, msp: list[DXFEntity], scale: float, warnings: list[str]
) -> CadPlan:
    labels = _labels(msp, scale)
    walls, rooms, openings = _read_entities(doc, msp, scale, warnings)
    spaces = []
    for i in _drop_zones(rooms, warnings):
        names = [t for p, t in labels if _inside(p, rooms[i])]
        if len(names) > 1:
            warnings.append(f"room has {len(names)} labels ({', '.join(names)}): used the first")
        spaces.append(CadSpace(tuple(rooms[i]), names[0] if names else None))
    return CadPlan(tuple(walls), tuple(spaces), scale, tuple(warnings), tuple(openings))


def _relevant(e: DXFEntity) -> bool:
    return _layer_kind(e.dxf.layer) is not None or (
        isinstance(e, Insert) and _opening_kind(e.dxf.layer) is not None
    )


def _split_levels(msp: list[DXFEntity], warnings: list[str]) -> list[list[DXFEntity]]:
    """Group entities by the storey marker in their layer, lowest storey first.

    Only wall, room and opening layers count. Room labels without a marker are offered to every storey;
    any other unmarked geometry in a multi-storey drawing is refused, not placed by guess.
    """
    used = [e for e in msp if _relevant(e)]
    marked = {e.dxf.layer: _layer_level(e.dxf.layer) for e in used}
    numbers = sorted({n for n in marked.values() if n is not None})
    unmarked = sorted(
        {e.dxf.layer for e in used if marked[e.dxf.layer] is None and e.dxftype() not in TEXT_KINDS}
    )
    if len(numbers) <= 1:
        if numbers and unmarked:
            warnings.append(
                f"only some layers carry a storey marker (level {numbers[0]}); read as one storey"
            )
        return [msp]
    if len(numbers) > MAX_LEVELS:
        raise CadPlanError(f"{len(numbers)} storey markers in layer names (limit {MAX_LEVELS})")
    if unmarked:
        raise CadPlanError(
            f"{len(numbers)} storeys in layer names but no marker on: {', '.join(unmarked)}. "
            "Rename these layers with their storey (for example A-DOOR-L2)."
        )
    groups: dict[int, list[DXFEntity]] = {n: [] for n in numbers}
    for e in used:
        if (level := marked[e.dxf.layer]) is not None:
            groups[level].append(e)
        else:  # an unmarked label: matched to rooms by position on every storey
            for group in groups.values():
                group.append(e)
    return [groups[n] for n in numbers]


def read_dxf_levels(path: Path, unit_scale: float | None = None) -> list[CadPlan]:
    """Read one plan per storey, lowest first. Storeys come only from layer names (L2, 2F, 2 этаж)."""
    try:
        doc = ezdxf.readfile(path)
    except (OSError, ezdxf.DXFError) as exc:
        raise CadPlanError(f"{Path(path).name} is not a readable DXF file: {exc}") from exc
    scale = _scale(doc, unit_scale)
    msp = list(doc.modelspace())
    if sum(isinstance(e, Line) and _layer_kind(e.dxf.layer) == "wall" for e in msp) > MAX_LINES:
        raise CadPlanError("too many LINE entities")
    if (
        sum(
            e.dxf.row_count * e.dxf.column_count
            for e in msp
            if isinstance(e, Insert) and _opening_kind(e.dxf.layer)
        )
        > MAX_INSERTS
    ):
        raise CadPlanError("too many door/window block copies")
    shared: list[str] = []
    groups = _split_levels(msp, shared)
    plans = []
    for group in groups:
        warnings = list(shared) if not plans else []
        plans.append(_plan_for(doc, group, scale, warnings))
    for w in (w for p in plans for w in p.warnings):
        log.warning(w)
    return plans


def read_dxf_plan(path: Path, unit_scale: float | None = None) -> CadPlan:
    """Read walls, rooms and hosted openings from a single-storey 2D floor plan, in metres."""
    plans = read_dxf_levels(path, unit_scale)
    if len(plans) > 1:
        raise CadPlanError(f"{len(plans)} storeys found in layer names: use read_dxf_levels")
    return plans[0]
