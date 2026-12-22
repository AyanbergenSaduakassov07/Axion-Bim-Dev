"""Georeferencing checks from the pinned buildingSMART features (MIT).

GRF000 only activates the functional part and GRF002 is disabled upstream.
GRF004, GRF005 and GRF007 use the pyproj EPSG database, as upstream does (G-18).
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable
from functools import cache
from importlib.resources import files
from math import isclose

from ifcopenshell import entity_instance, file
from ifcopenshell.util.unit import calculate_unit_scale
from pyproj import CRS
from pyproj.crs import Datum
from pyproj.database import get_codes, query_crs_info
from pyproj.enums import PJType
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


# A datum field may hold the datum (EPSG:5109) or a CRS built directly on it (EPSG:5709): both are accepted.
# Deprecated codes are accepted: the step checks what a code identifies, not whether it is current.
_DATUM_TYPES = {
    "geodetic datum": (PJType.GEODETIC_REFERENCE_FRAME, PJType.GEOGRAPHIC_2D_CRS, PJType.GEOGRAPHIC_3D_CRS),
    "vertical datum": (PJType.VERTICAL_REFERENCE_FRAME, PJType.VERTICAL_CRS),
}
# Names the IFC 4.3 documentation uses as examples that EPSG does not know as a datum name or alias.
_DOCUMENTED_NAMES = {"geodetic datum": frozenset({"euref89"}), "vertical datum": frozenset()}
_OTHER = {"geodetic datum": "vertical datum", "vertical datum": "geodetic datum"}
_EPSG_CODE = re.compile(r"(?i)\s*EPSG\s*:?\s*(\d+)\b")
_CODE_FIRST = re.compile(r"\s*(\d{4,6})\s*:")  # "5941: NN2000 (Norway18B)"


def _normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


@cache
def _csmap_keys() -> frozenset[str]:
    """Normalised CS-MAP geodetic datum keys (data/bsi/csmap_datum_keys.csv, verbatim from bSI)."""
    with (
        files("axiom.rules")
        .joinpath("data", "bsi", "csmap_datum_keys.csv")
        .open(encoding="utf-8", newline="") as f
    ):
        return frozenset(
            _normalise(row["key"]) for row in csv.DictReader(line for line in f if line[0] != "#")
        )


@cache
def _datum_codes(kind: str) -> frozenset[str]:
    return frozenset(c for t in _DATUM_TYPES[kind] for c in get_codes("EPSG", t, allow_deprecated=True))


@cache
def _datum_names(kind: str) -> dict[str, tuple[str, str]]:
    """Normalised exact EPSG datum / datum-CRS name -> (code, name); only exact names, never fuzzy matches."""
    index: dict[str, tuple[str, str]] = {}
    for pj_type in _DATUM_TYPES[kind]:
        if "REFERENCE_FRAME" in pj_type.name:
            for code in get_codes("EPSG", pj_type, allow_deprecated=True):
                try:
                    name = Datum.from_epsg(int(code)).name
                except CRSError:
                    continue
                index.setdefault(_normalise(name), (code, name))
        else:
            for info in query_crs_info(auth_name="EPSG", pj_types=[pj_type], allow_deprecated=True):
                index.setdefault(_normalise(info.name), (info.code, info.name))
    return index


_UNJUDGED = "unjudged"


def _datum_problem(value: str, kind: str) -> str | None:
    """None when the value identifies `kind`; a message when it does not; _UNJUDGED for unknown names."""
    text = value.strip()
    match = _EPSG_CODE.match(text) or _CODE_FIRST.match(text)
    if text.upper().startswith("EPSG") or match:
        if not match:
            return f"{value} is not of the form EPSG:<code>"
        return None if match[1] in _datum_codes(kind) else f"{value} does not identify a {kind}"
    key = _normalise(text)
    if key in _datum_names(kind) or key in _DOCUMENTED_NAMES[kind]:
        return None
    other = _OTHER[kind]
    if key in _datum_names(other) or key in _DOCUMENTED_NAMES[other]:
        return f"{value} names a {other}, not a {kind}"
    if key in _csmap_keys():
        return (
            None
            if kind == "geodetic datum"
            else f"{value} is the CS-MAP key of a geodetic datum, not a {kind}"
        )
    return _UNJUDGED  # a name neither EPSG, the IFC documentation nor CS-MAP knows: no verdict


def _datum_result(crs: entity_instance, attribute: str, kind: str) -> _Result | None:
    value = _get(crs, attribute)
    if not isinstance(value, str):
        return None
    problem = _datum_problem(value, kind)
    if problem == _UNJUDGED:
        return None
    if problem is None:
        return crs, PASS
    return crs, _fail(f"crs:{attribute}", f"a {kind} (EPSG code or name)", value, problem)


def _grf004(model: file) -> Iterable[_Result]:
    if _schema(model) not in ("IFC4", "IFC4X3"):
        return
    for crs in model.by_type("IfcCoordinateReferenceSystem"):
        name = _get(crs, "Name")
        if isinstance(name, str) and name.startswith("EPSG:"):
            yield (
                crs,
                PASS
                if name in _epsg_codes()
                else _fail("crs:Name", "a code from the EPSG dataset", name, "Name is not an EPSG code"),
            )
        checks = [("GeodeticDatum", "geodetic datum")]
        if crs.is_a("IfcProjectedCRS"):
            checks.append(("VerticalDatum", "vertical datum"))
        for attribute, kind in checks:
            if result := _datum_result(crs, attribute, kind):
                yield result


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
    """Expected map-conversion scale is the quotient project_factor / crs_factor (1000 for a mm project on a
    metre CRS); an unset scale (1.0) is compared as the CRS factor against the project factor. Industry
    practice leaves it unset, so the finding is a warning."""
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
        expected = project_factor / crs_factor if scale != 1.0 else project_factor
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
        if result := _datum_result(crs, "VerticalDatum", "vertical datum"):
            yield result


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
        "An EPSG: CRS name is an EPSG code; geodetic and vertical datums identify a datum of that kind.",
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
        "The vertical datum of a projected CRS identifies a vertical datum (EPSG code or name).",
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
