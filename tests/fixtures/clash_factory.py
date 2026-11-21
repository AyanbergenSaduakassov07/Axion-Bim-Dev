"""Known IFC4 clash geometries, with each case in a separate bay."""

from __future__ import annotations

from dataclasses import dataclass
from math import isqrt, sqrt
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.profile
import ifcopenshell.api.project
import ifcopenshell.api.root
import ifcopenshell.api.unit
import numpy as np
import yaml

from tests.fixtures.factory import stable_guid

Point = tuple[float, float, float]


@dataclass(frozen=True)
class Label:
    pair: tuple[str, str]
    unit: str
    clash: bool
    distance_m: float


def load_labels() -> dict[str, Label]:
    labels = yaml.safe_load((Path(__file__).parent / "clash_labels.yaml").read_text(encoding="utf-8"))
    result = {}
    for case, label in labels.items():
        first, second = sorted(stable_guid(f"clash-{name}") for name in label["elements"])
        result[case] = Label((first, second), label["unit"], label["clash"], label["distance_m"])
    return result


def _model(millimetres: bool = False) -> tuple[ifcopenshell.file, ifcopenshell.entity_instance]:
    model = ifcopenshell.api.project.create_file(version="IFC4")
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="Clash fixture")
    length = ifcopenshell.api.unit.add_si_unit(
        model, unit_type="LENGTHUNIT", prefix="MILLI" if millimetres else None
    )
    ifcopenshell.api.unit.assign_unit(model, units=[length])
    context = ifcopenshell.api.context.add_context(model, context_type="Model")
    body = ifcopenshell.api.context.add_context(
        model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=context
    )
    return model, body


def _extrude(
    model: ifcopenshell.file,
    body: ifcopenshell.entity_instance,
    ifc_class: str,
    name: str,
    profile: ifcopenshell.entity_instance,
    *,
    origin: Point,
    depth: float,
    axis: Point = (0.0, 0.0, 1.0),
    x_axis: Point = (1.0, 0.0, 0.0),
) -> None:
    element = ifcopenshell.api.root.create_entity(model, ifc_class=ifc_class, name=name)
    element.GlobalId = stable_guid(f"clash-{name}")
    representation = ifcopenshell.api.geometry.add_profile_representation(
        model, context=body, profile=profile, depth=depth, cardinal_point=None
    )
    ifcopenshell.api.geometry.assign_representation(model, product=element, representation=representation)
    matrix = np.identity(4)
    matrix[:3, :3] = np.column_stack((x_axis, np.cross(axis, x_axis), axis))
    matrix[:3, 3] = origin
    ifcopenshell.api.geometry.edit_object_placement(model, product=element, matrix=matrix)


def _rectangle(model: ifcopenshell.file, x: float, y: float, scale: int = 1) -> ifcopenshell.entity_instance:
    return model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=x * scale, YDim=y * scale)


def _structure() -> ifcopenshell.file:
    model, body = _model()
    _extrude(
        model,
        body,
        "IfcBeam",
        "structure-deep",
        _rectangle(model, 1.0, 0.05),
        origin=(-0.5, 0.0, 0.025),
        depth=1.0,
        axis=(1.0, 0.0, 0.0),
        x_axis=(0.0, 1.0, 0.0),
    )
    section = _rectangle(model, 1.0, 1.0)
    for index, case in enumerate(("shallow", "touching", "gap"), start=1):
        _extrude(
            model, body, "IfcSlab", f"structure-{case}", section, origin=(4.0 * index, 0.0, 0.0), depth=0.6
        )
    _extrude(model, body, "IfcColumn", "structure-contained", section, origin=(16.0, 0.0, 0.0), depth=1.0)
    block = _rectangle(model, 0.22, 0.22)
    _extrude(model, body, "IfcColumn", "structure-lshape", block, origin=(20.3, 0.3, 0.0), depth=0.6)
    _extrude(model, body, "IfcBeam", "structure-diagonal", block, origin=(24.3, -0.3, 0.0), depth=0.6)
    for x, case in ((28.0, "near"), (32.0, "far")):
        _extrude(model, body, "IfcSlab", f"structure-{case}", section, origin=(x, 0.0, 0.0), depth=0.6)
    return model


def _mep(millimetres: bool = False) -> ifcopenshell.file:
    model, body = _model(millimetres)
    scale = 1000 if millimetres else 1
    circle = model.create_entity("IfcCircleProfileDef", ProfileType="AREA", Radius=0.1 * scale)
    # Offset the pipes from the structural faces' triangulation diagonals.
    for index, (case, top) in enumerate(
        (("deep", 0.3), ("shallow", 0.005), ("touching", 0.0), ("gap", -0.001))
    ):
        _extrude(
            model,
            body,
            "IfcPipeSegment",
            f"mep-{case}",
            circle,
            origin=(4.0 * index, 0.3, -0.3),
            depth=0.3 + top,
        )
    _extrude(
        model,
        body,
        "IfcDuctSegment",
        "mep-contained",
        _rectangle(model, 0.2, 0.2, scale),
        origin=(16.05, 0.05, 0.4),
        depth=0.2,
    )
    elbow = ifcopenshell.api.profile.add_arbitrary_profile(
        model,
        profile=[
            (-0.5, -0.5),
            (0.5, -0.5),
            (0.5, -0.3),
            (-0.3, -0.3),
            (-0.3, 0.5),
            (-0.5, 0.5),
            (-0.5, -0.5),
        ],
    )
    _extrude(model, body, "IfcDuctSegment", "mep-lshape", elbow, origin=(20.0, 0.0, 0.1), depth=0.4)
    diagonal = sqrt(0.5)
    _extrude(
        model,
        body,
        "IfcPipeSegment",
        "mep-diagonal",
        circle,
        origin=(23.5, -0.5, 0.25),
        depth=sqrt(2.0),
        axis=(diagonal, diagonal, 0.0),
        x_axis=(0.0, 0.0, 1.0),
    )
    for x, case, gap in ((28.0, "near", 0.030), (32.0, "far", 0.100)):
        _extrude(
            model,
            body,
            "IfcPipeSegment",
            f"mep-{case}",
            circle,
            origin=(x, 0.3, -gap),
            axis=(0, 0, -1),
            depth=0.3,
        )
    return model


def build_corpus() -> tuple[ifcopenshell.file, ifcopenshell.file, ifcopenshell.file]:
    """Return structure in metres, MEP in metres, and a matching MEP model in millimetres."""
    return _structure(), _mep(), _mep(millimetres=True)


def build_grid(cells: int) -> ifcopenshell.file:
    """Put one intersecting beam pair in each cell, with clear space between cells."""
    model, body = _model()
    section = _rectangle(model, 1.0, 1.0)
    width = isqrt(cells) + 1
    for index in range(cells):
        x, y = 3.0 * (index % width), 3.0 * (index // width)
        _extrude(model, body, "IfcBeam", f"grid-{index}-a", section, origin=(x, y, 0.0), depth=1.0)
        _extrude(
            model, body, "IfcBeam", f"grid-{index}-b", section, origin=(x + 0.7, y + 0.1, 0.2), depth=1.0
        )
    return model


def add_curve_body(model: ifcopenshell.file) -> str:
    context = next(
        c for c in model.by_type("IfcGeometricRepresentationContext") if c.ContextIdentifier == "Body"
    )
    points = [model.create_entity("IfcCartesianPoint", p) for p in ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0))]
    curve = model.create_entity("IfcPolyline", points)
    body = model.create_entity(
        "IfcShapeRepresentation",
        context,
        "Body",
        "GeometricSet",
        [model.create_entity("IfcGeometricSet", [curve])],
    )
    proxy = model.create_entity(
        "IfcBuildingElementProxy",
        stable_guid("clash-curve-body"),
        ObjectPlacement=model.by_type("IfcLocalPlacement")[0],
        Representation=model.create_entity("IfcProductDefinitionShape", Representations=[body]),
    )
    return proxy.GlobalId
