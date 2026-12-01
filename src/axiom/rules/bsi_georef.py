"""Georeferencing checks from the pinned buildingSMART features (MIT).

GRF000 only activates the functional part and GRF002 is disabled upstream.
GRF004, GRF005 and GRF007 require the upstream pyproj EPSG database.
"""

from __future__ import annotations

from collections.abc import Iterable

from ifcopenshell import entity_instance, file

from axiom.findings import Category
from axiom.rules.bsi import PASS, _Check, _fail, _get, _has_entity, _meta, _schema
from axiom.rules.engine import CheckResult, RuleMeta

_Result = tuple[entity_instance, CheckResult]


def _operation_values(context: entity_instance) -> tuple[dict, ...]:
    return tuple(
        operation.get_info(recursive=True, include_identifier=False, ignore=("SourceCRS",))
        for operation in _get(context, "HasCoordinateOperation") or ()
    )


def _grf001(model: file) -> Iterable[_Result]:
    cls = "IfcGeometricRepresentationContext"
    if _schema(model) != "IFC4X3" or not all(
        _has_entity(model, name) for name in (cls, "IfcCoordinateOperation")
    ):
        return
    contexts = model.by_type(cls, include_subtypes=False)
    if not contexts:
        return
    first, *others = contexts
    expected = _operation_values(first)
    for context in others:
        actual = _operation_values(context)
        if actual != expected:
            yield (
                context,
                _fail(
                    "coordinate_operations:identical",
                    f"same operation values as context #{first.id()}, excluding SourceCRS",
                    "different operation values"
                    if actual and expected
                    else "operation present in only one context",
                    "Representation contexts have different coordinate operations",
                ),
            )
            return
    if expected:
        yield first, PASS


def _grf003(model: file) -> Iterable[_Result]:
    classes = {
        "IFC4": ("IfcBuilding", "IfcProjectedCRS"),
        "IFC4X3": ("IfcFacility", "IfcCoordinateReferenceSystem"),
    }.get(_schema(model))
    if classes is None or not all(_has_entity(model, name) for name in classes):
        return
    spatial_class, crs_class = classes
    population = model.by_type(spatial_class)
    if population:
        yield (
            population[0],
            (
                PASS
                if model.by_type(crs_class)
                else _fail(
                    "crs:presence",
                    f"at least one {crs_class}",
                    "no coordinate reference system",
                    f"The model contains {spatial_class} without the required {crs_class}",
                    warning=True,
                )
            ),
        )


def _grf006(model: file) -> Iterable[_Result]:
    cls = "IfcCoordinateReferenceSystem"
    if _schema(model) != "IFC4X3" or not all(_has_entity(model, name) for name in (cls, "IfcWellKnownText")):
        return
    for crs in model.by_type(cls):
        name = crs.Name or ""
        linked = bool(_get(crs, "WellKnownText"))
        if not linked and name.startswith("EPSG:"):
            continue
        yield (
            crs,
            (
                PASS
                if name == "WKT" and linked
                else _fail(
                    f"crs:wkt:{crs.id()}",
                    "Name WKT and a linked IfcWellKnownText",
                    f"Name {name!r}, WKT reference {'present' if linked else 'absent'}",
                    "The CRS name and its well-known text reference do not agree",
                )
            ),
        )


def _grf008(model: file) -> Iterable[_Result]:
    cls = "IfcRigidOperation"
    if _schema(model) != "IFC4X3" or not _has_entity(model, cls):
        return
    for operation in model.by_type(cls):
        for attribute in ("FirstCoordinate", "SecondCoordinate"):
            measure = _get(operation, attribute)
            if measure is None:
                continue
            actual = measure.is_a()
            # The feature and exact-type step use IfcPlaneAngleUnit literally.
            yield (
                operation,
                (
                    PASS
                    if actual in ("IfcLengthMeasure", "IfcPlaneAngleUnit")
                    else _fail(
                        f"rigid_operation:{attribute}:{operation.id()}",
                        "IfcLengthMeasure or IfcPlaneAngleUnit",
                        actual,
                        f"{attribute} has an unsupported measure type",
                    )
                ),
            )


_PORTED = (
    (
        "GRF001",
        "Identical-coordinate-operations",
        "Representation contexts have identical operation values when excluding SourceCRS.",
        _grf001,
    ),
    (
        "GRF003",
        "CRS-presence-with-spatial-entities",
        "IFC4 buildings require a projected CRS and IFC4X3 facilities require a CRS.",
        _grf003,
    ),
    (
        "GRF006",
        "WKT-specification-for-missing-EPSG",
        "A CRS without an EPSG prefix, or with linked well-known text, requires both the WKT name and link.",
        _grf006,
    ),
    (
        "GRF008",
        "Rigid-operation-units",
        "Rigid operation coordinates have an exact type of IfcLengthMeasure or IfcPlaneAngleUnit.",
        _grf008,
    ),
)

BSI_GEOREF_RULES: tuple[tuple[RuleMeta, _Check], ...] = tuple(
    (
        _meta(
            rule_id,
            f"GRF/{rule_id}_{stem}.feature",
            stem.replace("-", " "),
            description,
            category=Category.SPATIAL,
            warning=rule_id == "GRF003",
        ),
        check,
    )
    for rule_id, stem, description, check in _PORTED
)
