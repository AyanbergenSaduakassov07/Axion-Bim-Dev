"""Georeferencing checks from the pinned buildingSMART features (MIT).

GRF000 only activates the functional part and GRF002 is disabled upstream.
GRF004, GRF005 and GRF007 use the pyproj EPSG database, as upstream does (G-18).
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import cache
from math import isclose

from ifcopenshell import entity_instance, file
from ifcopenshell.util.unit import calculate_unit_scale
from pyproj import CRS
from pyproj.database import query_crs_info
from pyproj.exceptions import CRSError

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
                    "crs:wkt",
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
            if not isinstance(measure, entity_instance):
                continue
            actual = measure.is_a()
            # The feature and exact-type step use IfcPlaneAngleUnit literally.
            yield (
                operation,
                (
                    PASS
                    if actual in ("IfcLengthMeasure", "IfcPlaneAngleUnit")
                    else _fail(
                        f"rigid_operation:{attribute}",
                        "IfcLengthMeasure or IfcPlaneAngleUnit",
                        actual,
                        f"{attribute} has an unsupported measure type",
                    )
                ),
            )


@cache
def _epsg_codes() -> frozenset[str]:
    return frozenset(f"EPSG:{crs.code}" for crs in query_crs_info(auth_name="EPSG"))


def _epsg_values(model: file) -> Iterable[tuple[entity_instance, str, str]]:
    for crs in model.by_type("IfcCoordinateReferenceSystem"):
        attributes = ("Name", "GeodeticDatum", *(("VerticalDatum",) if crs.is_a("IfcProjectedCRS") else ()))
        for attribute in attributes:
            value = _get(crs, attribute)
            if isinstance(value, str) and value.startswith("EPSG:"):
                yield crs, attribute, value


def _grf004(model: file) -> Iterable[_Result]:
    if _schema(model) not in ("IFC4", "IFC4X3"):
        return
    for crs, attribute, value in _epsg_values(model):
        yield (
            crs,
            PASS
            if value in _epsg_codes()
            else _fail(
                f"crs:{attribute}", "a code from the EPSG dataset", value, f"{attribute} is not an EPSG code"
            ),
        )


def _crs(value: str) -> CRS | None:
    try:
        return CRS.from_string(value)
    except CRSError:
        return None


def _horizontal_unit_factors(crs: CRS | None) -> set[float]:
    projected = (
        next((sub for sub in crs.sub_crs_list if sub.is_projected), None) if crs and crs.is_compound else crs
    )
    if projected is None or not projected.is_projected:
        return set()
    return {
        float(axis.unit_conversion_factor)
        for axis in projected.coordinate_system.axis_list
        if axis.direction in {"east", "west", "north", "south"} and (axis.unit_conversion_factor or 0) > 0
    }


def _grf005(model: file) -> Iterable[_Result]:
    """Upstream divides the CRS unit by the project unit (1000 for a mm project on a metre CRS) and the
    feature is industry practice, so it reports a warning; kept as upstream for parity."""
    if _schema(model) not in ("IFC4", "IFC4X3") or not _has_entity(model, "IfcMapConversion"):
        return
    project_factor = calculate_unit_scale(model, "LENGTHUNIT")
    for conversion in model.by_type("IfcMapConversion"):
        target = _get(conversion, "TargetCRS")
        if target is None:
            yield conversion, PASS
            continue
        factors = _horizontal_unit_factors(_crs(target.Name or ""))
        if len(factors) != 1:
            message = "Could not determine a unique horizontal unit for the target CRS"
            yield conversion, _fail("map_conversion:scale", "one horizontal unit", target.Name, message, True)
            continue
        (crs_factor,) = factors
        scale = _get(conversion, "Scale") or 1.0
        expected = crs_factor / project_factor if scale != 1.0 else project_factor
        actual = scale if scale != 1.0 else crs_factor
        if isclose(expected, actual, abs_tol=0.0, rel_tol=1e-9):
            yield conversion, PASS
        else:
            yield conversion, _fail("map_conversion:scale", f"{expected:g}", f"{actual:g}",
                                    "Map conversion scale does not reflect the CRS and project length units",
                                    warning=True)  # fmt: skip


def _grf007(model: file) -> Iterable[_Result]:
    if _schema(model) not in ("IFC4", "IFC4X3"):
        return
    for crs in model.by_type("IfcProjectedCRS"):
        value = _get(crs, "VerticalDatum")
        if value not in _epsg_codes():
            continue
        vertical = CRS.from_string(value)
        yield (
            crs,
            PASS
            if vertical.is_compound or vertical.is_vertical
            else _fail("crs:vertical_datum", "a vertical or compound CRS", vertical.type_name,
                       "VerticalDatum does not refer to a CRS with a vertical component"),
        )  # fmt: skip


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
        "GRF004",
        "Valid-EPSG-prefix-in-coordinate-reference-system",
        "A CRS name or datum starting with EPSG: refers to a code in the EPSG dataset.",
        _grf004,
    ),
    (
        "GRF005",
        "CRS-unit-type-differences",
        "The map conversion scale reflects the project and target CRS length units.",
        _grf005,
    ),
    (
        "GRF006",
        "WKT-specification-for-missing-EPSG",
        "A CRS without an EPSG prefix, or with linked well-known text, requires both the WKT name and link.",
        _grf006,
    ),
    (
        "GRF007",
        "valid-vertical-datum-crs-type",
        "An EPSG vertical datum of a projected CRS is a vertical or compound CRS.",
        _grf007,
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
            warning=rule_id in ("GRF003", "GRF005"),
        ),
        check,
    )
    for rule_id, stem, description, check in _PORTED
)
