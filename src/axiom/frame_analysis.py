"""Linear-elastic Euler–Bernoulli frames in SI units."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from math import hypot
from typing import Annotated

import numpy as np
from numpy.polynomial import Polynomial
from numpy.typing import NDArray
from pydantic import Field, StrictBool, StrictFloat, StrictInt

METHOD_VERSION = "frame2d-v1"
WARNING = (
    "Engineering aid, not a code check. Linear elastic, small displacements, "
    "no buckling, no load combinations unless entered."
)
MAX_NODES = 200
MAX_MEMBERS = 600
MAX_LOADS = 2000

Id = Annotated[StrictInt, Field(gt=0, lt=2**53)]
Number = Annotated[StrictFloat, Field(allow_inf_nan=False)]
Positive = Annotated[Number, Field(gt=0)]
Vector = NDArray[np.float64]


class FrameInputError(ValueError):
    """The frame cannot be solved with the given inputs."""


@dataclass(frozen=True)
class FrameNode:
    id: Id
    x_m: Number
    y_m: Number


@dataclass(frozen=True)
class FrameMember:
    id: Id
    start_node: Id
    end_node: Id
    e_pa: Positive
    a_m2: Positive
    i_m4: Positive


@dataclass(frozen=True)
class FrameSupport:
    node_id: Id
    fix_x: StrictBool = False
    fix_y: StrictBool = False
    fix_rz: StrictBool = False


@dataclass(frozen=True)
class NodalLoad:
    node_id: Id
    fx_n: Number = 0.0
    fy_n: Number = 0.0
    mz_nm: Number = 0.0


@dataclass(frozen=True)
class MemberLoad:
    member_id: Id
    udl_n_per_m: Number


@dataclass(frozen=True)
class NodeDisplacement:
    ux_m: float
    uy_m: float
    rz_rad: float


@dataclass(frozen=True)
class Reaction:
    fx_n: float
    fy_n: float
    mz_nm: float


@dataclass(frozen=True)
class EndForces:
    n_n: float
    v_n: float
    m_nm: float


@dataclass(frozen=True)
class MemberForces:
    start: EndForces
    end: EndForces
    max_n_n: float
    max_v_n: float
    max_m_nm: float
    max_transverse_displacement_m: float
    # Deflection relative to the line between the deformed member ends: the value an L/x check uses.
    max_chord_deflection_m: float = 0.0


@dataclass(frozen=True)
class FramePlane:
    """Plane axes in the source analysis model's coordinate system."""

    origin_m: list[float]
    x_axis: list[float]
    y_axis: list[float]


@dataclass(frozen=True)
class FrameResult:
    displacements: dict[int, NodeDisplacement]
    reactions: dict[int, Reaction]
    member_forces: dict[int, MemberForces]
    method_version: str = METHOD_VERSION
    warning: str = WARNING
    plane: FramePlane | None = None
    element_global_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _Element:
    dofs: NDArray[np.intp]
    length: float
    ei: float
    transform: Vector
    stiffness: Vector
    udl: float

    def equivalent_load(self) -> Vector:
        shear = self.udl * self.length / 2
        moment = shear * self.length / 6
        return np.array([0, shear, moment, 0, shear, -moment])


def _element(
    member: FrameMember, nodes: dict[int, FrameNode], node_dofs: dict[int, NDArray[np.intp]], udl: float
) -> _Element:
    if member.start_node not in nodes or member.end_node not in nodes:
        raise FrameInputError(f"member {member.id} references an unknown node")
    start, end = nodes[member.start_node], nodes[member.end_node]
    dx, dy = end.x_m - start.x_m, end.y_m - start.y_m
    length = hypot(dx, dy)
    if not np.isfinite(length) or length == 0:
        raise FrameInputError(f"member {member.id} must have a finite, positive length")
    c, s = dx / length, dy / length
    transform = np.kron(np.eye(2), [[c, s, 0], [-s, c, 0], [0, 0, 1]])
    ei = member.e_pa * member.i_m4
    axial = member.e_pa * member.a_m2 / length
    bend = ei / length
    shear = 12 * bend / length**2
    couple = 6 * bend / length
    stiffness = np.array(
        [
            [axial, 0, 0, -axial, 0, 0],
            [0, shear, couple, 0, -shear, couple],
            [0, couple, 4 * bend, 0, -couple, 2 * bend],
            [-axial, 0, 0, axial, 0, 0],
            [0, -shear, -couple, 0, shear, -couple],
            [0, couple, 2 * bend, 0, -couple, 4 * bend],
        ]
    )
    dofs = np.concatenate((node_dofs[member.start_node], node_dofs[member.end_node]))
    return _Element(dofs, length, ei, transform, stiffness, udl)


def _coordinates(nodes: Sequence[FrameNode], members: Sequence[FrameMember]) -> dict[int, FrameNode]:
    coords = {node.id: node for node in nodes}
    if len(coords) != len(nodes) or len({member.id for member in members}) != len(members):
        raise FrameInputError("node and member IDs must be unique within their tables")
    if not all(np.isfinite([node.x_m, node.y_m]).all() for node in nodes):
        raise FrameInputError("node coordinates must be finite")
    properties = np.array([(member.e_pa, member.a_m2, member.i_m4) for member in members])
    if not np.isfinite(properties).all() or (properties <= 0).any():
        raise FrameInputError("member E, A and I must be finite and positive")
    return coords


def _loads(
    entries: Sequence[NodalLoad | MemberLoad], node_dofs: dict[int, NDArray[np.intp]], member_ids: set[int]
) -> tuple[Vector, dict[int, float]]:
    force = np.zeros(3 * len(node_dofs))
    udl: dict[int, float] = {}
    for load in entries:
        if isinstance(load, NodalLoad):
            if load.node_id not in node_dofs:
                raise FrameInputError(f"load references unknown node {load.node_id}")
            components = [load.fx_n, load.fy_n, load.mz_nm]
            if not np.isfinite(components).all():
                raise FrameInputError("load components must be finite")
            force[node_dofs[load.node_id]] += components
        else:
            if load.member_id not in member_ids:
                raise FrameInputError(f"load references unknown member {load.member_id}")
            if not np.isfinite(load.udl_n_per_m):
                raise FrameInputError("load components must be finite")
            udl[load.member_id] = udl.get(load.member_id, 0.0) + load.udl_n_per_m
    return force, udl


def _restraints(
    supports: Sequence[FrameSupport], node_dofs: dict[int, NDArray[np.intp]]
) -> NDArray[np.bool_]:
    fixed = np.zeros(3 * len(node_dofs), dtype=bool)
    seen = set()
    for support in supports:
        if support.node_id not in node_dofs:
            raise FrameInputError(f"support references unknown node {support.node_id}")
        if support.node_id in seen:
            raise FrameInputError(f"duplicate support at node {support.node_id}")
        seen.add(support.node_id)
        fixed[node_dofs[support.node_id]] = [support.fix_x, support.fix_y, support.fix_rz]
    if not fixed.any():
        raise FrameInputError("mechanism: the frame has no restrained degrees of freedom")
    return fixed


def _displacements(stiffness: Vector, force: Vector, fixed: NDArray[np.bool_]) -> Vector:
    free = ~fixed
    answer = np.zeros_like(force)
    if not free.any():
        return answer
    reduced = stiffness[np.ix_(free, free)]
    diagonal = np.diag(reduced)
    message = "mechanism: the frame stiffness matrix is singular or numerically ill-conditioned"
    if (diagonal <= 0).any():
        raise FrameInputError(message)
    # Scale rotation and translation DOFs before checking rank.
    scale = np.sqrt(diagonal)
    normalized = reduced / scale[:, None] / scale[None, :]
    try:
        eigenvalues = np.linalg.eigvalsh(normalized)
        if eigenvalues[0] <= np.finfo(float).eps * len(scale) * eigenvalues[-1]:
            raise FrameInputError(message)
        answer[free] = np.linalg.solve(normalized, force[free] / scale) / scale
    except np.linalg.LinAlgError as exc:
        raise FrameInputError(message) from exc
    return answer


def _max_deflection(element: _Element, local: Vector) -> tuple[float, float]:
    """Return (max absolute transverse displacement, max deflection from the end chord)."""
    length = element.length
    v0, slope0, v1, slope1 = local[[1, 2, 4, 5]]
    r0, r1 = slope0 * length, slope1 * length
    # Hermite interpolation plus the zero-end-displacement and zero-end-slope UDL solution.
    udl = element.udl * length**4 / (24 * element.ei)
    v = Polynomial([v0, r0, 3 * (v1 - v0) - 2 * r0 - r1 + udl, 2 * (v0 - v1) + r0 + r1 - 2 * udl, udl])
    stations = [root.real for root in v.deriv().roots() if np.isreal(root) and 0 < root.real < 1]
    sag = v - Polynomial([v0, v1 - v0])
    sag_stations = [root.real for root in sag.deriv().roots() if np.isreal(root) and 0 < root.real < 1]
    return (
        float(max(abs(v0), abs(v1), *(abs(v(x)) for x in stations))),
        float(max([0.0, *(abs(sag(x)) for x in sag_stations)])),
    )


def _member_forces(element: _Element, displacement: Vector) -> MemberForces:
    local = element.transform @ displacement[element.dofs]
    ends = element.stiffness @ local - element.equivalent_load()
    start, end = EndForces(*map(float, ends[:3])), EndForces(*map(float, ends[3:]))
    moment = max(abs(start.m_nm), abs(end.m_nm))
    if element.udl:
        station = -start.v_n / element.udl
        if 0 < station < element.length:  # The bending moment peaks where shear vanishes.
            moment = max(moment, abs(-start.m_nm + start.v_n * station / 2))
    return MemberForces(
        start,
        end,
        max(abs(start.n_n), abs(end.n_n)),
        max(abs(start.v_n), abs(end.v_n)),
        moment,
        *_max_deflection(element, local),
    )


def _solve(
    nodes: Sequence[FrameNode],
    members: Sequence[FrameMember],
    supports: Sequence[FrameSupport],
    loads: Sequence[NodalLoad | MemberLoad],
) -> FrameResult:
    coords = _coordinates(nodes, members)
    dofs = {node.id: np.arange(i * 3, (i + 1) * 3) for i, node in enumerate(nodes)}
    force, udl = _loads(loads, dofs, {member.id for member in members})
    fixed = _restraints(supports, dofs)
    elements = {member.id: _element(member, coords, dofs, udl.get(member.id, 0.0)) for member in members}
    stiffness = np.zeros((force.size, force.size))
    for element in elements.values():
        transform = element.transform
        stiffness[np.ix_(element.dofs, element.dofs)] += transform.T @ element.stiffness @ transform
        force[element.dofs] += transform.T @ element.equivalent_load()
    displacement = _displacements(stiffness, force, fixed)
    reaction = np.where(fixed, stiffness @ displacement - force, 0.0)
    return FrameResult(
        displacements={node: NodeDisplacement(*map(float, displacement[idx])) for node, idx in dofs.items()},
        reactions={
            node: Reaction(*map(float, reaction[idx])) for node, idx in dofs.items() if fixed[idx].any()
        },
        member_forces={member: _member_forces(element, displacement) for member, element in elements.items()},
    )


def solve_frame(
    nodes: Sequence[FrameNode],
    members: Sequence[FrameMember],
    supports: Sequence[FrameSupport],
    loads: Sequence[NodalLoad | MemberLoad],
) -> FrameResult:
    """Solve one frame. Local +x runs start to end, +y is 90° CCW and +Mz is CCW.

    End forces act on the member at its ends. UDL is signed along local +y.
    shortcut: plane frames only, upgrade to PyNite for 3D.
    """
    if not 2 <= len(nodes) <= MAX_NODES or not 1 <= len(members) <= MAX_MEMBERS:
        raise FrameInputError(f"a frame requires 2–{MAX_NODES} nodes and 1–{MAX_MEMBERS} members")
    if len(supports) > MAX_NODES or len(loads) > MAX_LOADS:
        raise FrameInputError(f"use at most {MAX_NODES} supports and {MAX_LOADS} loads")
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            return _solve(nodes, members, supports, loads)
    except (ArithmeticError, np.linalg.LinAlgError) as exc:
        raise FrameInputError("input magnitudes are outside the numerical range of the frame solver") from exc
