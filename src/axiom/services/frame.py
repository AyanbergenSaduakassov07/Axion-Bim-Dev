"""Build a solver input from explicit SI data or an immutable IFC analysis model."""

from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Annotated

import ifcopenshell
import numpy as np
from ifcopenshell.util import element, unit
from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError
from sqlalchemy import Engine

from axiom import structural
from axiom.beam_inputs import _load_section, _material_value, _si_scale, _Unsupported
from axiom.frame_analysis import (
    MAX_LOADS,
    MAX_MEMBERS,
    MAX_NODES,
    FrameInputError,
    FrameMember,
    FrameNode,
    FramePlane,
    FrameResult,
    FrameSupport,
    Id,
    MemberLoad,
    NodalLoad,
    Positive,
    Vector,
    solve_frame,
)
from axiom.jobs import isolated
from axiom.repo.scope import project_of
from axiom.services import browse

DIRECTION_TOL = 1e-8
PLANAR_TOL_M = 1e-7
Load = NodalLoad | MemberLoad
Axes = tuple[Vector, Vector, Vector]
Ifc = ifcopenshell.file
Entity = ifcopenshell.entity_instance


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FrameFormIn(_Request):
    nodes: list[FrameNode] = Field(min_length=2, max_length=MAX_NODES)
    members: list[FrameMember] = Field(min_length=1, max_length=MAX_MEMBERS)
    supports: list[FrameSupport] = Field(max_length=MAX_NODES)
    loads: list[Load] = Field(max_length=MAX_LOADS)


class FrameMemberProperties(_Request):
    member_id: Id
    e_pa: Positive | None = None
    a_m2: Positive | None = None
    i_m4: Positive | None = None


class FrameIfcIn(_Request):
    revision_id: Annotated[StrictInt, Field(gt=0, lt=2**63)]
    model_step_id: Id
    load_group_step_id: Annotated[StrictInt, Field(ge=0, lt=2**53)] | None = None
    member_properties: list[FrameMemberProperties] = Field(default_factory=list, max_length=MAX_MEMBERS)
    loads: list[Load] | None = Field(default=None, max_length=MAX_LOADS)


def analyze(engine: Engine, files_dir: Path, project_id: int, body: FrameFormIn | FrameIfcIn) -> FrameResult:
    project_of(engine, "project", project_id)
    if isinstance(body, FrameFormIn):
        return solve_frame(body.nodes, body.members, body.supports, body.loads)
    if project_of(engine, "revision", body.revision_id) != project_id:
        raise LookupError("resource not found")
    path = browse.revision_file(engine, files_dir, body.revision_id)
    form, plane, global_ids = isolated.call("axiom.jobs.tasks:frame_input", path, body)
    return _solve_import(form, plane, global_ids)


def solve_ifc(ifc: Ifc, body: FrameIfcIn) -> FrameResult:
    """Solve the selected T4 model in an opened IFC file."""
    return _solve_import(*_ifc_input(ifc, body))


def _solve_import(form: FrameFormIn, plane: FramePlane, global_ids: list[str]) -> FrameResult:
    return replace(
        solve_frame(form.nodes, form.members, form.supports, form.loads),
        plane=plane,
        element_global_ids=global_ids,
    )


def _unit_scale(ifc: Ifc, kind: str) -> float:
    declared = unit.get_project_unit(ifc, kind) if ifc.by_type("IfcProject") else None
    if declared is not None:
        try:
            scale = _si_scale(declared)
        except (AttributeError, TypeError, ValueError, ArithmeticError):
            scale = float("nan")
        if np.isfinite(scale) and scale > 0:
            return scale
    raise FrameInputError(f"IFC analysis requires a valid {kind} unit")


def _xyz(coords: structural.Coordinates | None) -> Vector:
    if coords is None or len(coords) not in (2, 3) or not np.isfinite(coords).all():
        raise FrameInputError("IFC analysis requires finite node and member endpoint coordinates")
    return np.array(coords if len(coords) == 3 else [*coords, 0.0], dtype=float)


def _direction(vector: Vector) -> Vector:
    magnitude = np.linalg.norm(vector)
    if not np.isfinite(magnitude) or magnitude <= DIRECTION_TOL:
        raise FrameInputError("IFC analysis has a missing or invalid axis")
    return vector / magnitude


def _basis(normal: Vector, reference: Vector) -> Vector:
    along = _direction(reference - (reference @ normal) * normal)
    return np.column_stack((along, np.cross(normal, along), normal))


def _ifc_axes(axes: Entity | None) -> Vector:
    if axes is None:
        return np.eye(3)
    normal = _direction(_xyz(list(axes.Axis.DirectionRatios))) if axes.Axis else np.eye(3)[2]
    reference = _xyz(list(axes.RefDirection.DirectionRatios)) if axes.RefDirection else np.eye(3)[0]
    return _basis(normal, reference)


def _plane(points: Vector, declared: Entity | None) -> tuple[Vector, Vector]:
    relative = points - points[0]
    _, singular, vectors = np.linalg.svd(relative, full_matrices=False)
    if len(singular) == 3 and np.max(np.abs(relative @ vectors[2])) > PLANAR_TOL_M:
        raise FrameInputError("3D model: plane solver not applicable")
    if declared is not None:
        basis = _ifc_axes(declared)
        if np.max(np.abs(relative @ basis[:, 2])) > PLANAR_TOL_M:
            raise FrameInputError("IFC nodes do not lie in the declared analysis plane")
        return points[0], basis
    if len(singular) >= 2 and singular[1] > PLANAR_TOL_M:
        normal = vectors[2]
        normal *= np.sign(normal[np.argmax(np.abs(normal))])
    else:
        along = vectors[0]
        candidate = min(np.eye(3)[::-1], key=lambda axis: abs(axis @ along))
        normal = _direction(candidate - (candidate @ along) * along)
    return points[0], _basis(normal, np.eye(3)[np.argmin(np.abs(normal))])


def _constraint(components: dict[str, structural.Component], kind: str, *, legacy: bool) -> Vector:
    values = [components.get(f"{kind}Stiffness{axis}", {}).get("value") for axis in "XYZ"]

    def fixed(value: float | bool | None) -> bool:
        return value is True or (legacy and value == -1)

    if any(value is not None and not fixed(value) and value != 0 for value in values):
        raise FrameInputError("IFC spring supports are outside the plane solver's scope")
    return np.diag([float(fixed(value)) for value in values])


def _support(
    connection: structural.PointConnection, axes: Vector, basis: Vector, *, legacy: bool
) -> FrameSupport:
    components = connection["boundary_conditions"] or {}
    in_axes = axes.T @ basis
    kind = "Linear" if legacy else "Translational"
    translation = in_axes[:, :2].T @ _constraint(components, kind, legacy=legacy) @ in_axes[:, :2]
    rotation = in_axes[:, 2] @ _constraint(components, "Rotational", legacy=legacy) @ in_axes[:, 2]
    flags = np.array([translation[0, 0], translation[1, 1], rotation])
    if abs(translation[0, 1]) > DIRECTION_TOL or not np.allclose(
        flags, flags.round(), atol=DIRECTION_TOL, rtol=0
    ):
        raise FrameInputError("IFC support fixities must align with the frame plane axes")
    return FrameSupport(connection["step_id"], *map(bool, flags.round()))


def _properties(ifc: Ifc, member: Entity, override: FrameMemberProperties) -> tuple[float, float, float]:
    association = element.get_material(member, should_skip_usage=True)
    profiles = (
        (association.MaterialProfiles or ())
        if association and association.is_a("IfcMaterialProfileSet")
        else ()
    )
    profile = profiles[0].Profile if len(profiles) == 1 else None
    material = profiles[0].Material if len(profiles) == 1 else association
    elastic, area, inertia = override.e_pa, override.a_m2, override.i_m4
    if elastic is None and material and material.is_a("IfcMaterial"):
        value = _material_value(ifc, material, "Pset_MaterialMechanical", "YoungModulus")
        elastic = value.value if value else None
    if profile is not None and (area is None or inertia is None):
        try:
            section = _load_section(ifc, profile, 1.0)
        except _Unsupported:
            section = None
        if section is not None:
            area = area if area is not None else section.area
            # Circular profiles have the same I about every centroidal bending axis.
            if inertia is None and profile.is_a() in ("IfcCircleProfileDef", "IfcCircleHollowProfileDef"):
                inertia = section.ix
    if elastic is None or area is None or inertia is None:
        raise FrameInputError(f"IFC member {member.id()} requires explicit E, A and I where unavailable")
    return elastic, area, inertia


def _member_end_ids(
    source: structural.Member, entity: Entity, coords: dict[int, Vector], scale: float
) -> tuple[int, int]:
    items = list(structural._reference_items(entity))
    if (
        entity.is_a() != "IfcStructuralCurveMember"
        or entity.PredefinedType != "RIGID_JOINED_MEMBER"
        or len(items) != 1
        or not items[0].is_a("IfcEdge")
    ):
        raise FrameInputError("IFC analysis requires straight, prismatic, rigid-jointed curve members")
    edge = items[0].EdgeElement if items[0].is_a("IfcOrientedEdge") else items[0]
    curve = getattr(edge, "EdgeGeometry", None)
    if edge is None or (edge.is_a() != "IfcEdge" and (curve is None or not curve.is_a("IfcLine"))):
        raise FrameInputError("IFC curved member geometry is outside the plane solver's scope")
    for relation in entity.ConnectedBy or ():
        if relation.is_a("IfcRelConnectsWithEccentricity") or any(
            getattr(relation, key, None) is not None
            for key in ("AppliedCondition", "AdditionalConditions", "SupportedLength")
        ):
            raise FrameInputError(
                "IFC member releases, eccentricities and distributed supports are unsupported"
            )
    ids = [ref["step_id"] for ref in source["connections"]]
    ends = source["end_nodes"] or []
    if len(ids) == len(set(ids)) == len(ends) == 2 and all(node in coords for node in ids):
        start, end = (_xyz(point) * scale for point in ends)
        for i, j in (ids, ids[::-1]):
            if np.allclose(start, coords[i], rtol=0, atol=PLANAR_TOL_M) and np.allclose(
                end, coords[j], rtol=0, atol=PLANAR_TOL_M
            ):
                return i, j
    raise FrameInputError(f"IFC member {entity.id()} requires two matching point connections at its ends")


def _group_factors(
    selected: int, groups: dict[int, structural.LoadGroup], children: dict[int, set[int]]
) -> dict[int, float]:
    if selected == 0:
        return {0: 1.0}
    visiting: set[int] = set()

    @cache
    def expand(group_id: int) -> dict[int, float]:
        if group_id in visiting or group_id not in groups or len(visiting) >= 20:
            raise FrameInputError("IFC load combination has invalid or cyclic case references")
        visiting.add(group_id)
        group = groups[group_id]
        coefficient = group["coefficient"]
        if coefficient is None or not np.isfinite(coefficient):
            raise FrameInputError("IFC load group has a missing coefficient or a non-finite value")
        factors = {group_id: coefficient}
        for child in sorted(children.get(group_id, ())):
            for key, factor in expand(child).items():
                factors[key] = factors.get(key, 0.0) + coefficient * factor
        for case in group["cases"]:
            if case["factor"] is None:
                raise FrameInputError("IFC load combination has a missing factor")
            for key, factor in expand(case["case"]["step_id"]).items():
                factors[key] = factors.get(key, 0.0) + coefficient * case["factor"] * factor
        visiting.remove(group_id)
        return factors

    return expand(selected)


def _load_vector(ifc: Ifc, components: dict[str, structural.Component], name: str, kind: str) -> Vector:
    values = np.array([components[f"{name}{axis}"]["value"] or 0.0 for axis in "XYZ"], dtype=float)
    return values * _unit_scale(ifc, kind) if values.any() else values


def _reject_component(discarded: Vector, values: Vector, message: str) -> None:
    if np.max(np.abs(discarded)) > DIRECTION_TOL * np.max(np.abs(values)):
        raise FrameInputError(message)


def _point_load(
    ifc: Ifc, components: dict[str, structural.Component], target: int, axes: Vector, factor: float
) -> NodalLoad:
    force = axes @ _load_vector(ifc, components, "Force", "FORCEUNIT")
    moment = axes @ _load_vector(ifc, components, "Moment", "TORQUEUNIT")
    message = "IFC nodal load has an out-of-plane component"
    _reject_component(force[2:], force, message)
    _reject_component(moment[:2], moment, message)
    return NodalLoad(target, float(factor * force[0]), float(factor * force[1]), float(factor * moment[2]))


def _udl(
    ifc: Ifc,
    action: Entity,
    frame_axes: Axes,
    components: dict[str, structural.Component],
    member: Entity,
    *,
    factor: float,
) -> MemberLoad:
    if (
        getattr(action, "PredefinedType", None) != "CONST"
        or action.ProjectedOrTrue == "PROJECTED_LENGTH"
        or any(components[f"LinearMoment{axis}"]["value"] for axis in "XYZ")
    ):
        raise FrameInputError(
            "IFC member loads must be uniform forces per true length without distributed moments"
        )
    tangent, transverse, normal = frame_axes
    forces = _load_vector(ifc, components, "LinearForce", "LINEARFORCEUNIT")
    if action.GlobalOrLocal == "LOCAL_COORDS" and forces.any():
        axis = getattr(getattr(member, "Axis", None), "DirectionRatios", None)
        local_z = _xyz(list(axis) if axis is not None else None)
        local_y = _direction(np.cross(local_z, tangent))
        forces = np.column_stack((tangent, local_y, np.cross(tangent, local_y))) @ forces
    _reject_component(
        np.array([tangent @ forces, normal @ forces]),
        forces,
        "IFC member loads must act along the frame member's local y axis",
    )
    return MemberLoad(member.id(), float(factor * (transverse @ forces)))


def _ifc_load(
    ifc: Ifc,
    source: structural.Load,
    basis: Vector,
    nodes: dict[int, Vector],
    members: dict[int, Axes],
    *,
    factor: float,
) -> Load:
    target = source["target"]["step_id"] if source["target"] is not None else None
    load = source["applied_load"]
    action = ifc.by_id(source["step_id"])
    if load is None or source["global_or_local"] not in ("GLOBAL_COORDS", "LOCAL_COORDS"):
        raise FrameInputError("IFC load is missing components or a coordinate system")
    if load["class"] == "IfcStructuralLoadSingleForce":
        if target not in nodes or source["class"] != "IfcStructuralPointAction":
            raise FrameInputError("IFC point load must target a node")
        system = (
            getattr(ifc.by_id(target), "ConditionCoordinateSystem", None)
            if source["global_or_local"] == "LOCAL_COORDS"
            else None
        )
        axes = _ifc_axes(system)
        return _point_load(ifc, load["components"], target, basis.T @ axes, factor)
    if load["class"] == "IfcStructuralLoadLinearForce" and target in members:
        return _udl(ifc, action, members[target], load["components"], ifc.by_id(target), factor=factor)
    raise FrameInputError("IFC load type is unsupported by the plane solver")


def _import_loads(
    ifc: Ifc,
    body: FrameIfcIn,
    model: structural.Model,
    basis: Vector,
    *,
    nodes: dict[int, Vector],
    members: dict[int, Axes],
) -> list[Load]:
    selected = body.load_group_step_id
    if body.loads is not None:
        if selected is not None:
            raise FrameInputError("choose an IFC load group or enter replacement loads")
        return body.loads
    scopes = [
        entry["load_group"]["step_id"] if entry["load_group"] is not None else 0 for entry in model["loads"]
    ]
    groups = {entry["step_id"]: entry for entry in model["load_groups"]}
    children = {
        key: {
            child.id()
            for child, _ in structural._group_items(ifc.by_id(key))
            if child.is_a("IfcStructuralLoadGroup") and child.PredefinedType == "LOAD_GROUP"
        }
        for key, group in groups.items()
        if group["predefined_type"] == "LOAD_CASE"
    }
    if selected is None:
        candidates = set(scopes)
        for parent, subset in children.items():
            if subset.intersection(scopes):
                candidates.difference_update(subset)
                candidates.add(parent)
        if len(candidates) > 1:
            raise FrameInputError("select one IFC load group or enter replacement loads")
        if not candidates:
            return []
        (selected,) = candidates
    factors = _group_factors(selected, groups, children)
    return [
        _ifc_load(ifc, source, basis, nodes, members, factor=factors[scope])
        for source, scope in zip(model["loads"], scopes, strict=True)
        if factors.get(scope, 0.0) != 0.0
    ]


def _ifc_members(
    ifc: Ifc,
    model: structural.Model,
    body: FrameIfcIn,
    coords: dict[int, Vector],
    scale: float,
    *,
    normal: Vector,
) -> tuple[list[FrameMember], dict[int, Axes]]:
    overrides = {item.member_id: item for item in body.member_properties}
    if len(overrides) != len(body.member_properties) or not overrides.keys() <= {
        item["step_id"] for item in model["members"]
    }:
        raise FrameInputError(
            "member property overrides must name distinct members in the selected IFC model"
        )
    members, axes = [], {}
    for source in model["members"]:
        member_id = source["step_id"]
        entity = ifc.by_id(member_id)
        start, end = _member_end_ids(source, entity, coords, scale)
        direction = coords[end] - coords[start]
        tangent = _direction(direction - (direction @ normal) * normal)
        axes[member_id] = (tangent, np.cross(normal, tangent), normal)
        props = overrides.get(member_id) or FrameMemberProperties(member_id=member_id)
        members.append(FrameMember(member_id, start, end, *_properties(ifc, entity, props)))
    return members, axes


def _ifc_input(ifc: Ifc, body: FrameIfcIn) -> tuple[FrameFormIn, FramePlane, list[str]]:
    model = next(
        (item for item in structural.read_analysis(ifc)["models"] if item["step_id"] == body.model_step_id),
        None,
    )
    if model is None:
        raise LookupError("IFC analysis model not found")
    if not 2 <= len(model["connections"]) <= MAX_NODES or not 1 <= len(model["members"]) <= MAX_MEMBERS:
        raise FrameInputError(f"an IFC frame requires 2–{MAX_NODES} nodes and 1–{MAX_MEMBERS} members")
    entity = ifc.by_id(model["step_id"])
    placements = {
        ifc.by_id(item["step_id"]).ObjectPlacement for item in [*model["connections"], *model["members"]]
    }
    shared = getattr(entity, "SharedPlacement", None)
    if len(placements) > 1 or (shared is not None and shared not in placements):
        raise FrameInputError("IFC analysis items must share a coordinate system")
    scale = _unit_scale(ifc, "LENGTHUNIT")
    coords = {item["step_id"]: _xyz(item["coordinates"]) * scale for item in model["connections"]}
    if not all(np.isfinite(point).all() for point in coords.values()):
        raise FrameInputError("IFC coordinates are outside the numerical range of the frame solver")
    origin, basis = _plane(np.stack(list(coords.values())), entity.OrientationOf2DPlane)
    nodes = [FrameNode(key, *map(float, (point - origin) @ basis[:, :2])) for key, point in coords.items()]
    supports = [
        _support(
            item,
            _ifc_axes(getattr(ifc.by_id(item["step_id"]), "ConditionCoordinateSystem", None)),
            basis,
            legacy=ifc.schema == "IFC2X3",
        )
        for item in model["connections"]
        if item["boundary_conditions"]
    ]
    members, axes = _ifc_members(ifc, model, body, coords, scale, normal=basis[:, 2])
    loads = _import_loads(ifc, body, model, basis, nodes=coords, members=axes)
    plane = FramePlane(origin.tolist(), basis[:, 0].tolist(), basis[:, 1].tolist())
    physical_ids = {
        ref["global_id"] for m in model["members"] if (ref := m["physical_element"]) and ref.get("global_id")
    }
    try:
        form = FrameFormIn(nodes=nodes, members=members, supports=supports, loads=loads)
    except ValidationError as exc:
        raise FrameInputError("IFC model has invalid or out-of-range frame inputs") from exc
    return form, plane, sorted(physical_ids)
