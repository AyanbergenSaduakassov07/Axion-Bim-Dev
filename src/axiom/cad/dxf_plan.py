"""Read a 2D DXF floor plan into walls and rooms (metres). Units are never guessed."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from ezdxf.entities import DXFEntity

log = logging.getLogger(__name__)

# $INSUNITS code -> metres per drawing unit (0 = unspecified).
INSUNITS_TO_M = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0}
WALL_HINTS = ("wall", "стен", "a-wall")
ROOM_HINTS = ("room", "space", "помещ", "a-area")
MIN_WALL_ASPECT = 3.0
TEXT_KINDS = ("TEXT", "MTEXT")


class CadPlanError(ValueError):
    """The drawing cannot be read without guessing."""


@dataclass(frozen=True)
class CadWall:
    start: tuple[float, float]
    end: tuple[float, float]
    thickness: float


@dataclass(frozen=True)
class CadSpace:
    points: tuple[tuple[float, float], ...]
    label: str | None


@dataclass(frozen=True)
class CadPlan:
    walls: tuple[CadWall, ...]
    spaces: tuple[CadSpace, ...]
    unit_scale_used: float
    warnings: tuple[str, ...] = field(default_factory=tuple)


def _layer_kind(layer: str) -> str | None:
    low = layer.lower()
    if any(h in low for h in WALL_HINTS):
        return "wall"
    if any(h in low for h in ROOM_HINTS):
        return "space"
    return None


def _scale(doc: ezdxf.document.Drawing, override: float | None) -> float:
    if override is not None:
        if override <= 0:
            raise CadPlanError("unit_scale must be positive")
        return override
    scale = INSUNITS_TO_M.get(int(doc.header.get("$INSUNITS", 0)))
    if scale is None:
        raise CadPlanError("drawing units unspecified: pass unit_scale (metres per drawing unit)")
    return scale


def _wall_from_outline(pts: list[tuple[float, float]]) -> CadWall | None:
    """A thin rectangle becomes a centre-line plus thickness; anything else is not a wall."""
    if len(pts) != 4:
        return None
    edges = [math.dist(pts[i], pts[(i + 1) % 4]) for i in range(4)]
    long_pair = (0, 2) if edges[0] + edges[2] >= edges[1] + edges[3] else (1, 3)
    short_pair = tuple(i for i in range(4) if i not in long_pair)
    length, thickness = edges[long_pair[0]], edges[short_pair[0]]
    if thickness <= 0 or length / thickness < MIN_WALL_ASPECT:
        return None
    if abs(edges[long_pair[0]] - edges[long_pair[1]]) > 1e-6 * length:
        return None  # not a parallelogram
    # Centre-line joins the midpoints of the two short edges.
    a, b = short_pair
    mid = lambda i: (  # noqa: E731
        (pts[i][0] + pts[(i + 1) % 4][0]) / 2,
        (pts[i][1] + pts[(i + 1) % 4][1]) / 2,
    )
    return CadWall(mid(a), mid(b), thickness)


def _labels(entities: list[DXFEntity], scale: float) -> list[tuple[tuple[float, float], str]]:
    out = []
    for e in entities:
        if e.dxftype() not in TEXT_KINDS:
            continue
        text = (e.dxf.text if e.dxftype() == "TEXT" else e.text).strip()
        if text:
            x, y, _ = e.dxf.insert
            out.append(((x * scale, y * scale), text))
    return out


def _inside(point: tuple[float, float], poly: list[tuple[float, float]]) -> bool:
    x, y = point
    hit = False
    for i, (x1, y1) in enumerate(poly):
        x2, y2 = poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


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
    spaces: list[CadSpace] = []
    warnings: list[str] = []
    line_layers: set[str] = set()
    for e in msp:
        kind = _layer_kind(e.dxf.layer)
        if kind is None:
            continue
        if e.dxftype() == "LINE":
            line_layers.add(e.dxf.layer)
        if e.dxftype() != "LWPOLYLINE" or not e.closed:
            continue
        pts = [(x * scale, y * scale) for x, y in e.get_points("xy")]
        if kind == "space":
            name = next((t for p, t in labels if _inside(p, pts)), None)
            spaces.append(CadSpace(tuple(pts), name))
        elif (wall := _wall_from_outline(pts)) is not None:
            walls.append(wall)
        else:
            warnings.append(f"wall outline on layer {e.dxf.layer} is not a thin rectangle: skipped")
    warnings += [f"unsupported entity: LINE on layer {layer}" for layer in sorted(line_layers)]
    for w in warnings:
        log.warning(w)
    return CadPlan(tuple(walls), tuple(spaces), scale, tuple(warnings))
