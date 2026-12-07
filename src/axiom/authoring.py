"""Build multi-storey IFC4 models from element specs (walls, slabs, openings, spaces, furniture, stairs).

Coordinates are metres; x/y are plan coordinates, z is relative to the storey elevation.
Every element is created from a plain dict spec, so a storey can be replayed onto another one
(copy_storey) and an agent can send many elements in one call. Concept geometry, not for construction.
"""

import math
from dataclasses import dataclass, field
from typing import Any

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.feature
import ifcopenshell.api.geometry
import ifcopenshell.api.georeference
import ifcopenshell.api.material
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.style
import ifcopenshell.api.unit
import numpy as np

MAX_STOREYS = 60
MAX_SPAN_M = 300.0
CONCRETE = "Reinforced concrete C30/37"
# structural classes get concrete by default; walls choose their own material in _wall
DEFAULT_MATERIAL = {"IfcColumn": CONCRETE, "IfcBeam": CONCRETE, "IfcSlab": CONCRETE, "IfcStair": CONCRETE}
# viewer colours (r, g, b, transparency), keyed by material name first, then IFC class
COLOURS = {
    CONCRETE: (0.72, 0.71, 0.68, 0.0),
    "Gypsum board partition": (0.93, 0.92, 0.89, 0.0),
    "IfcWindow": (0.55, 0.75, 0.9, 0.55),
    "IfcDoor": (0.62, 0.45, 0.3, 0.0),
    "IfcFurniture": (0.78, 0.62, 0.42, 0.0),
    "IfcRoof": (0.35, 0.36, 0.38, 0.0),
    "IfcSpace": (0.6, 0.8, 0.65, 0.85),
}
RISER_TARGET_M = 0.165  # comfortable office riser; actual riser = storey height / risers

# kind → (IfcFurniture predefined type, default width, depth, height in m)
FURNITURE: dict[str, tuple[str, float, float, float]] = {
    "desk": ("DESK", 1.6, 0.8, 0.75),
    "chair": ("CHAIR", 0.6, 0.6, 0.9),
    "table": ("TABLE", 3.0, 1.2, 0.75),
    "sofa": ("SOFA", 2.0, 0.9, 0.8),
    "cabinet": ("FILECABINET", 0.8, 0.45, 1.9),
    "shelf": ("SHELF", 1.2, 0.4, 2.0),
}


RV12_HEADER = "ViewDefinition [ReferenceView_V1.2]"


def new_ifc4() -> ifcopenshell.file:
    """An empty IFC4 file declaring Reference View 1.2; writers keep to its Annex B types (MVD-002)."""
    model = ifcopenshell.api.project.create_file(version="IFC4")
    model.header.file_description.description = (RV12_HEADER,)
    return model


def closed_profile(model: ifcopenshell.file, pts: list[tuple[float, float]]) -> ifcopenshell.entity_instance:
    """An area profile bounded by pts; RV 1.2 has no IfcPolyline or IfcRectangleProfileDef."""
    corners = [(float(x), float(y)) for x, y in pts]
    points = model.create_entity("IfcCartesianPointList2D", CoordList=[*corners, corners[0]])
    curve = model.create_entity("IfcIndexedPolyCurve", Points=points, SelfIntersect=False)
    return model.create_entity("IfcArbitraryClosedProfileDef", ProfileType="AREA", OuterCurve=curve)


class AuthoringError(ValueError):
    """A spec the builder refuses; the message says which field and why."""


def _num(
    spec: dict[str, Any],
    key: str,
    default: float | None = None,
    low: float = -MAX_SPAN_M,
    high: float = MAX_SPAN_M,
) -> float:
    value = spec.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise AuthoringError(f"{spec.get('type', 'element')}: '{key}' must be a number")
    if not low <= value <= high:
        raise AuthoringError(f"{spec.get('type', 'element')}: '{key}'={value} outside {low}..{high}")
    return float(value)


def _polygon(spec: dict[str, Any]) -> list[tuple[float, float]]:
    """'points': [[x, y], ...] or a rectangle 'x', 'y', 'width', 'depth'."""
    if "points" in spec:
        pts = spec["points"]
        if not isinstance(pts, list) or len(pts) < 3:
            raise AuthoringError(f"{spec.get('type')}: 'points' needs at least 3 [x, y] pairs")
        return [(_num({"v": p[0]}, "v"), _num({"v": p[1]}, "v")) for p in pts]
    x, y = _num(spec, "x"), _num(spec, "y")
    w, d = _num(spec, "width", low=0.05), _num(spec, "depth", low=0.05)
    return [(x, y), (x + w, y), (x + w, y + d), (x, y + d)]


def _area(pts: list[tuple[float, float]]) -> float:
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1], strict=True))) / 2


def _matrix(x: float, y: float, z: float, angle: float = 0.0) -> np.ndarray:
    m = np.eye(4)
    c, s = math.cos(angle), math.sin(angle)
    m[:2, :2] = ((c, -s), (s, c))
    m[:3, 3] = (x, y, z)
    return m


@dataclass
class Storey:
    entity: ifcopenshell.entity_instance
    elevation: float
    height: float
    specs: list[dict[str, Any]] = field(default_factory=list)
    hosts: dict[str, tuple[ifcopenshell.entity_instance, np.ndarray, float]] = field(default_factory=dict)


class Building:
    """An IFC4 project with site, building and storeys; add elements storey by storey."""

    def __init__(
        self, name: str, storey_heights: list[float], description: str = "", crs: str | None = None
    ) -> None:
        if not name.strip() or len(name) > 80:
            raise AuthoringError("name must have 1 to 80 characters")
        if not 1 <= len(storey_heights) <= MAX_STOREYS:
            raise AuthoringError(f"between 1 and {MAX_STOREYS} storeys")
        self.name = name
        self.model = new_ifc4()
        project = self._create("IfcProject", name)
        project.Description = (
            description or "Concept model built with Axiom authoring — not for construction."
        )
        units = [
            ifcopenshell.api.unit.add_si_unit(self.model, unit_type=t)
            for t in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")
        ]
        ifcopenshell.api.unit.assign_unit(self.model, units=units)
        ctx = ifcopenshell.api.context.add_context(self.model, context_type="Model")
        self.body = ifcopenshell.api.context.add_context(
            self.model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx
        )
        site, self.building = self._create("IfcSite", "Site"), self._create("IfcBuilding", name)
        for parent, child in ((project, site), (site, self.building)):
            ifcopenshell.api.aggregate.assign_object(self.model, products=[child], relating_object=parent)
            ifcopenshell.api.geometry.edit_object_placement(self.model, product=child)
        if crs:  # e.g. "EPSG:32642"; model origin = map origin until the surveyor gives real offsets
            ifcopenshell.api.georeference.add_georeferencing(self.model)
            ifcopenshell.api.georeference.edit_georeferencing(self.model, projected_crs={"Name": crs})
        self.materials: dict[str, ifcopenshell.entity_instance] = {}
        self.styles: dict[str, ifcopenshell.entity_instance] = {}
        self.storeys: list[Storey] = []
        elevation = 0.0
        for i, h in enumerate(storey_heights):
            height = _num({"type": "storey", "h": h}, "h", low=2.4, high=12.0)
            self._add_storey(f"Level {i + 1:02d}", elevation, height)
            elevation += height

    def _create(
        self, ifc_class: str, name: str, predefined: str | None = None
    ) -> ifcopenshell.entity_instance:
        return ifcopenshell.api.root.create_entity(
            self.model, ifc_class=ifc_class, name=name, predefined_type=predefined
        )

    def _add_storey(self, name: str, elevation: float, height: float) -> None:
        entity = self._create("IfcBuildingStorey", name)
        entity.Elevation = elevation
        ifcopenshell.api.aggregate.assign_object(self.model, products=[entity], relating_object=self.building)
        ifcopenshell.api.geometry.edit_object_placement(
            self.model, product=entity, matrix=_matrix(0, 0, elevation)
        )
        self.storeys.append(Storey(entity, elevation, height))

    def storey(self, index: int) -> Storey:
        if not 0 <= index < len(self.storeys):
            raise AuthoringError(f"storey index {index} outside 0..{len(self.storeys) - 1}")
        return self.storeys[index]

    # ---- public API ------------------------------------------------------------------------------

    def add(self, storey_index: int, specs: list[dict[str, Any]]) -> list[str]:
        """Create every spec on the storey; returns one short label per element."""
        st = self.storey(storey_index)
        labels = []
        for spec in specs:
            kind = spec.get("type")
            maker = _MAKERS.get(kind)  # type: ignore[arg-type]
            if maker is None:
                raise AuthoringError(f"unknown element type {kind!r}; use one of {sorted(_MAKERS)}")
            product = maker(self, st, spec)
            st.specs.append(dict(spec))
            labels.append(f"{product.is_a()} {product.Name}")
        return labels

    def copy_storey(self, source: int, targets: list[int]) -> int:
        """Replay every element of storey `source` onto each target storey; returns elements created."""
        specs = list(self.storey(source).specs)
        return sum(len(self.add(t, specs)) for t in targets if t != source)

    def summary(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for product in self.model.by_type("IfcElement") + self.model.by_type("IfcSpace"):
            counts[product.is_a()] = counts.get(product.is_a(), 0) + 1
        return {
            "name": self.name,
            "storeys": [
                {
                    "index": i,
                    "name": s.entity.Name,
                    "elevation_m": s.elevation,
                    "height_m": s.height,
                    "elements": len(s.specs),
                }
                for i, s in enumerate(self.storeys)
            ],
            "counts": dict(sorted(counts.items())),
        }

    def to_bytes(self) -> bytes:
        return self.model.to_string().encode("utf-8")

    # ---- helpers used by element makers ---------------------------------------------------------

    def place(
        self,
        st: Storey,
        product: ifcopenshell.entity_instance,
        matrix: np.ndarray,
        representation: ifcopenshell.entity_instance | None,
    ) -> None:
        if not product.is_a("IfcOpeningElement"):  # openings hang off their host via IfcRelVoidsElement
            ifcopenshell.api.spatial.assign_container(
                self.model, products=[product], relating_structure=st.entity
            )
        if representation is not None:
            ifcopenshell.api.geometry.assign_representation(
                self.model, product=product, representation=representation
            )
            self.paint(product, product.is_a())
        if product.is_a() in DEFAULT_MATERIAL:
            self.material(product, DEFAULT_MATERIAL[product.is_a()])
        world = matrix.copy()
        world[2, 3] += st.elevation
        ifcopenshell.api.geometry.edit_object_placement(self.model, product=product, matrix=world)

    def box(self, dx: float, dy: float, dz: float) -> ifcopenshell.entity_instance:
        """A box from (0, 0, 0) to (dx, dy, dz) in the product's local axes."""
        return self.extrusion([(0, 0), (dx, 0), (dx, dy), (0, dy)], dz)

    def extrusion(self, pts: list[tuple[float, float]], depth: float) -> ifcopenshell.entity_instance:
        return ifcopenshell.api.geometry.add_profile_representation(
            self.model, context=self.body, profile=closed_profile(self.model, pts), depth=depth
        )

    def material(self, product: ifcopenshell.entity_instance, name: str) -> None:
        if name not in self.materials:
            self.materials[name] = ifcopenshell.api.material.add_material(self.model, name=name)
        ifcopenshell.api.material.assign_material(
            self.model, products=[product], material=self.materials[name]
        )
        self.paint(product, name)

    def paint(self, product: ifcopenshell.entity_instance, key: str) -> None:
        """Colour the body geometry so viewers show walls, glass and furniture apart (not white-on-white)."""
        if key not in COLOURS or not product.Representation:
            return
        if key not in self.styles:
            r, g, b, transparency = COLOURS[key]
            style = ifcopenshell.api.style.add_style(self.model, name=key)
            ifcopenshell.api.style.add_surface_style(
                self.model,
                style=style,
                ifc_class="IfcSurfaceStyleShading",
                attributes={
                    "SurfaceColour": {"Name": None, "Red": r, "Green": g, "Blue": b},
                    "Transparency": transparency,
                },
            )
            self.styles[key] = style
        for shape in product.Representation.Representations:
            ifcopenshell.api.style.assign_representation_styles(
                self.model, shape_representation=shape, styles=[self.styles[key]]
            )

    def pset(
        self, product: ifcopenshell.entity_instance, name: str, props: dict[str, Any], qto: bool = False
    ) -> None:
        if qto:
            q = ifcopenshell.api.pset.add_qto(self.model, product=product, name=name)
            ifcopenshell.api.pset.edit_qto(self.model, qto=q, properties=props)
        else:
            p = ifcopenshell.api.pset.add_pset(self.model, product=product, name=name)
            ifcopenshell.api.pset.edit_pset(self.model, pset=p, properties=props)


# ---- element makers: (building, storey, spec) → product --------------------------------------------


def _wall(b: Building, st: Storey, spec: dict[str, Any]) -> ifcopenshell.entity_instance:
    """{'type': 'wall', 'from': [x, y], 'to': [x, y], 'thickness', 'height'?, 'id'?, 'name'?, 'external'?}"""
    (x1, y1), (x2, y2) = spec.get("from", (None, None)), spec.get("to", (None, None))
    x1, y1, x2, y2 = (_num({"type": "wall", "v": v}, "v") for v in (x1, y1, x2, y2))
    length = math.hypot(x2 - x1, y2 - y1)
    if length < 0.1:
        raise AuthoringError("wall: shorter than 0.1 m")
    thickness = _num(spec, "thickness", 0.2, 0.05, 1.5)
    height = _num(spec, "height", st.height, 0.3, 12.0)
    external = bool(spec.get("external", False))
    wall = b._create(
        "IfcWall",
        spec.get("name") or ("External wall" if external else "Partition"),
        "SOLIDWALL" if external or spec.get("load_bearing") else "PARTITIONING",
    )
    rep = ifcopenshell.api.geometry.add_wall_representation(
        b.model, context=b.body, length=length, height=height, thickness=thickness, offset=-thickness / 2
    )
    matrix = _matrix(x1, y1, 0.0, math.atan2(y2 - y1, x2 - x1))
    b.place(st, wall, matrix, rep)
    b.material(
        wall,
        str(
            spec.get("material")
            or (CONCRETE if external or spec.get("load_bearing") else "Gypsum board partition")
        ),
    )
    b.pset(
        wall,
        "Pset_WallCommon",
        {"IsExternal": external, "LoadBearing": bool(spec.get("load_bearing", False))},
    )
    b.pset(
        wall,
        "Qto_WallBaseQuantities",
        {"Length": length, "Height": height, "Width": thickness, "NetSideArea": length * height},
        qto=True,
    )
    if spec.get("id"):
        st.hosts[str(spec["id"])] = (wall, matrix, thickness)
    return wall


def _opening(b: Building, st: Storey, spec: dict[str, Any], kind: str) -> ifcopenshell.entity_instance:
    """{'type': 'door'|'window', 'host': wall id, 'offset': m along wall, 'width', 'height', 'sill'?}"""
    host = st.hosts.get(str(spec.get("host")))
    if host is None:
        raise AuthoringError(
            f"{kind}: host wall {spec.get('host')!r} not found on {st.entity.Name}; give the wall an 'id'"
        )
    wall, wall_matrix, t = host
    is_door = kind == "door"
    width = _num(spec, "width", 0.9 if is_door else 1.5, 0.3, 6.0)
    height = _num(spec, "height", 2.1 if is_door else 1.5, 0.3, 6.0)
    sill = 0.0 if is_door else _num(spec, "sill", 0.9, 0.0, 6.0)
    offset = _num(spec, "offset", low=0.0)
    hole = b._create("IfcOpeningElement", f"{kind} opening", "OPENING")
    local = wall_matrix @ _matrix(offset, -t / 2 - 0.01, sill)
    b.place(st, hole, local, b.box(width, t + 0.02, height))
    ifcopenshell.api.feature.add_feature(b.model, feature=hole, element=wall)
    ifc_class, name = (
        ("IfcDoor", spec.get("name") or "Door") if is_door else ("IfcWindow", spec.get("name") or "Window")
    )
    filler = b._create(ifc_class, name, "DOOR" if is_door else "WINDOW")
    filler.OverallWidth, filler.OverallHeight = width, height
    lining = {"LiningDepth": t, "LiningThickness": 0.05}
    rep = (
        ifcopenshell.api.geometry.add_door_representation
        if is_door
        else ifcopenshell.api.geometry.add_window_representation
    )(b.model, context=b.body, overall_height=height, overall_width=width, lining_properties=lining)
    b.place(st, filler, wall_matrix @ _matrix(offset, -t / 2, sill), rep)
    ifcopenshell.api.feature.add_filling(b.model, opening=hole, element=filler)
    if is_door and spec.get("fire_rating"):
        b.pset(filler, "Pset_DoorCommon", {"FireRating": str(spec["fire_rating"])})
    return filler


def _slab(b: Building, st: Storey, spec: dict[str, Any]) -> ifcopenshell.entity_instance:
    """{'type': 'slab'|'roof', points or x/y/width/depth, 'thickness'?, 'z'?} top face at z"""
    pts = _polygon(spec)
    thickness = _num(spec, "thickness", 0.25, 0.05, 2.0)
    roof = spec["type"] == "roof"
    z = _num(spec, "z", st.height if roof else 0.0)
    slab = b._create(
        "IfcSlab", spec.get("name") or ("Roof slab" if roof else "Floor slab"), "ROOF" if roof else "FLOOR"
    )
    b.place(st, slab, _matrix(0, 0, z - thickness), b.extrusion(pts, thickness))
    area = _area(pts)
    b.pset(
        slab,
        "Qto_SlabBaseQuantities",
        {"Width": thickness, "NetArea": area, "NetVolume": area * thickness},
        qto=True,
    )
    return slab


def _space(b: Building, st: Storey, spec: dict[str, Any]) -> ifcopenshell.entity_instance:
    """{'type': 'space', points or rect, 'name': number, 'long_name': e.g. 'Open office', 'category'?}"""
    pts = _polygon(spec)
    height = _num(spec, "height", st.height - 0.3, 2.0, 12.0)
    space = b._create("IfcSpace", str(spec.get("name") or "Space"), "INTERNAL")
    space.LongName = spec.get("long_name")
    if spec.get("category"):
        space.ObjectType = str(spec["category"])
    ifcopenshell.api.aggregate.assign_object(b.model, products=[space], relating_object=st.entity)
    ifcopenshell.api.geometry.assign_representation(
        b.model, product=space, representation=b.extrusion(pts, height)
    )
    ifcopenshell.api.geometry.edit_object_placement(
        b.model, product=space, matrix=_matrix(0, 0, st.elevation)
    )
    area = _area(pts)
    b.pset(
        space,
        "Qto_SpaceBaseQuantities",
        {"NetFloorArea": area, "GrossFloorArea": area, "Height": height},
        qto=True,
    )
    return space


def _column(b: Building, st: Storey, spec: dict[str, Any]) -> ifcopenshell.entity_instance:
    """{'type': 'column', 'x', 'y' (centre), 'width'?, 'depth'?, 'height'?}"""
    w, d = _num(spec, "width", 0.4, 0.1, 3.0), _num(spec, "depth", spec.get("width", 0.4), 0.1, 3.0)
    h = _num(spec, "height", st.height, 0.5, 12.0)
    col = b._create("IfcColumn", spec.get("name") or "Column", "COLUMN")
    b.place(st, col, _matrix(_num(spec, "x") - w / 2, _num(spec, "y") - d / 2, 0.0), b.box(w, d, h))
    b.pset(col, "Pset_ColumnCommon", {"LoadBearing": True, "IsExternal": False})
    b.pset(
        col,
        "Qto_ColumnBaseQuantities",
        {"Length": h, "CrossSectionArea": w * d, "NetVolume": w * d * h},
        qto=True,
    )
    return col


def _beam(b: Building, st: Storey, spec: dict[str, Any]) -> ifcopenshell.entity_instance:
    """{'type': 'beam', 'from': [x, y], 'to': [x, y], 'width'?, 'depth'?} hung below the storey ceiling."""
    (x1, y1), (x2, y2) = spec["from"], spec["to"]
    length = math.hypot(x2 - x1, y2 - y1)
    w, d = _num(spec, "width", 0.3, 0.1, 2.0), _num(spec, "depth", 0.5, 0.1, 3.0)
    beam = b._create("IfcBeam", spec.get("name") or "Beam", "BEAM")
    m = _matrix(x1, y1, st.height - d, math.atan2(y2 - y1, x2 - x1)) @ _matrix(0, -w / 2, 0)
    b.place(st, beam, m, b.box(length, w, d))
    b.pset(
        beam,
        "Qto_BeamBaseQuantities",
        {"Length": length, "CrossSectionArea": w * d, "NetVolume": w * d * length},
        qto=True,
    )
    return beam


def _furniture(b: Building, st: Storey, spec: dict[str, Any]) -> ifcopenshell.entity_instance:
    """{'type': 'furniture', 'kind': desk|chair|table|sofa|cabinet|shelf, 'x', 'y', 'rotation'?, sizes?}"""
    kind = spec.get("kind")
    if kind not in FURNITURE:
        raise AuthoringError(f"furniture: kind must be one of {sorted(FURNITURE)}")
    predefined, w0, d0, h0 = FURNITURE[kind]
    w, d, h = (
        _num(spec, "width", w0, 0.2, 10),
        _num(spec, "depth", d0, 0.2, 10),
        _num(spec, "height", h0, 0.2, 4),
    )
    item = b._create("IfcFurniture", spec.get("name") or kind.capitalize(), predefined)
    angle = math.radians(_num(spec, "rotation", 0.0, -360, 360))
    b.place(st, item, _matrix(_num(spec, "x"), _num(spec, "y"), 0.0, angle), b.box(w, d, h))
    return item


def _stair(b: Building, st: Storey, spec: dict[str, Any]) -> ifcopenshell.entity_instance:
    """{'type': 'stair', 'x', 'y' (start of the bottom step), 'direction': deg, 'width'?, 'going'?}
    One straight flight climbing the full storey height; risers = height / ~0.165 m."""
    width, going = _num(spec, "width", 1.2, 0.8, 4.0), _num(spec, "going", 0.3, 0.22, 0.4)
    risers = max(2, round(st.height / RISER_TARGET_M))
    rise = st.height / risers
    steps = [(0.0, 0.0)]
    for i in range(risers):
        steps += [(i * going, (i + 1) * rise), ((i + 1) * going, (i + 1) * rise)]
    steps += [(risers * going, max(0.0, (risers - 1) * rise - 0.2)), (going, 0.0)]  # soffit, 0.2 m waist
    stair = b._create("IfcStair", spec.get("name") or "Stair", "STRAIGHT_RUN_STAIR")
    a = math.radians(_num(spec, "direction", 0.0, -360, 360))
    m = np.eye(4)
    dx, dy = math.cos(a), math.sin(a)
    # local X along the run, local Y up, local Z (extrusion = width) to the right of the run
    m[:3, 0], m[:3, 1], m[:3, 2] = (dx, dy, 0), (0, 0, 1), (dy, -dx, 0)
    m[:3, 3] = (_num(spec, "x"), _num(spec, "y"), 0.0)
    b.place(st, stair, m, b.extrusion(steps, width))
    b.pset(
        stair,
        "Pset_StairCommon",
        {
            "NumberOfRiser": risers,
            "NumberOfTreads": risers - 1,
            "RiserHeight": round(rise, 4),
            "TreadLength": going,
        },
    )
    return stair


_MAKERS = {
    "wall": _wall,
    "door": lambda b, s, p: _opening(b, s, p, "door"),
    "window": lambda b, s, p: _opening(b, s, p, "window"),
    "slab": _slab,
    "roof": _slab,
    "space": _space,
    "column": _column,
    "beam": _beam,
    "furniture": _furniture,
    "stair": _stair,
}
