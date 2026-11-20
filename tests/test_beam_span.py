from collections.abc import Callable
from pathlib import Path

import ifcopenshell
import pytest

from axiom.extract.beam_span import BeamSpan, SpanUnavailable, extract_beam_span

Point = tuple[float, float, float]
IDS_FIXTURES = Path(__file__).parent / "fixtures" / "ids" / "conformance"


@pytest.fixture
def beam_model(ifc_path: Callable[[str], Path]) -> tuple[ifcopenshell.file, ifcopenshell.entity_instance]:
    model = ifcopenshell.open(str(ifc_path("clean")))
    return model, next(beam for beam in model.by_type("IfcBeam") if beam.Name == "B1")


def _add_axis(
    model: ifcopenshell.file, beam: ifcopenshell.entity_instance, points: tuple[tuple[float, ...], ...]
) -> None:
    axis = model.create_entity(
        "IfcShapeRepresentation",
        model.by_type("IfcGeometricRepresentationContext", include_subtypes=False)[0],
        "Axis",
        "Curve3D",
        [model.create_entity("IfcPolyline", [model.create_entity("IfcCartesianPoint", p) for p in points])],
    )
    beam.Representation.Representations = (*beam.Representation.Representations, axis)


def _assert_span(span: BeamSpan | SpanUnavailable, start: Point, end: Point, source: str) -> None:
    assert isinstance(span, BeamSpan)
    assert span.source == source
    assert span.start_m == pytest.approx(start, abs=1e-6)
    assert span.end_m == pytest.approx(end, abs=1e-6)
    assert span.span_m == pytest.approx(6.0, abs=1e-6)


@pytest.mark.parametrize("name", ["clean", "weird_units"])
def test_extruded_beam_span_is_in_metres(ifc_path: Callable[[str], Path], name: str) -> None:
    model = ifcopenshell.open(str(ifc_path(name)))
    beam = next(beam for beam in model.by_type("IfcBeam") if beam.Name == "B1")

    _assert_span(extract_beam_span(model, beam), (0, 0, 2.75), (6, 0, 2.75), "body_extrusion")


def test_extrusion_composes_parent_and_solid_placements(beam_model: tuple) -> None:
    model, beam = beam_model
    placement = model.create_entity(
        "IfcAxis2Placement3D",
        model.create_entity("IfcCartesianPoint", (10.0, 20.0, 30.0)),
        model.create_entity("IfcDirection", (0.0, 0.0, 1.0)),
        model.create_entity("IfcDirection", (0.0, 1.0, 0.0)),
    )
    beam.ObjectPlacement.PlacementRelTo = model.create_entity("IfcLocalPlacement", None, placement)
    solid = beam.Representation.Representations[0].Items[0]
    solid.Position.Location.Coordinates = (0.25, 0.5, 6.0)
    solid.ExtrudedDirection = model.create_entity("IfcDirection", (0.0, 0.0, -2.0))

    _assert_span(extract_beam_span(model, beam), (9.75, 26, 33.25), (9.75, 20, 33.25), "body_extrusion")


def test_explicit_axis_works_without_body_and_preserves_point_order(beam_model: tuple) -> None:
    model, beam = beam_model
    _add_axis(model, beam, ((0.0, 0.0, 6.0), (0.0, 0.0, 0.0)))
    beam.Representation.Representations = beam.Representation.Representations[1:]

    _assert_span(extract_beam_span(model, beam), (6, 0, 2.75), (0, 0, 2.75), "axis")


def test_parallel_axis_with_matching_end_stations_takes_priority(beam_model: tuple) -> None:
    model, beam = beam_model
    _add_axis(model, beam, ((0.2, 0.1, 6.0005), (0.2, 0.1, 0.0005)))

    _assert_span(extract_beam_span(model, beam), (6.0005, 0.2, 2.85), (0.0005, 0.2, 2.85), "axis")


@pytest.mark.parametrize(
    "points",
    [
        ((0, 0, 0.002), (0, 0, 6.002)),
        ((0, 0, 0), (6, 0, 0)),
        ((0, 0, 0), (0, 0.001, 6)),
        ((0, 0, 0), (0, 0, 0)),
        ((0, 0, 0), (0, 0, 3), (0, 0, 6)),
        ((0, 0), (0, 6)),
    ],
)
def test_invalid_or_conflicting_axis_prevents_body_fallback(
    beam_model: tuple, points: tuple[tuple[float, ...], ...]
) -> None:
    model, beam = beam_model
    _add_axis(model, beam, points)

    assert isinstance(extract_beam_span(model, beam), SpanUnavailable)


def test_ambiguous_axis_prevents_body_fallback(beam_model: tuple) -> None:
    model, beam = beam_model
    for _ in range(2):
        _add_axis(model, beam, ((0.0, 0.0, 0.0), (0.0, 0.0, 6.0)))

    assert isinstance(extract_beam_span(model, beam), SpanUnavailable)


def test_oblique_body_sweep_is_unavailable(beam_model: tuple) -> None:
    model, beam = beam_model
    solid = beam.Representation.Representations[0].Items[0]
    solid.ExtrudedDirection = model.create_entity("IfcDirection", (1.0, 0.0, 1.0))

    assert isinstance(extract_beam_span(model, beam), SpanUnavailable)


def test_missing_declared_length_unit_is_unavailable(beam_model: tuple) -> None:
    model, beam = beam_model
    units = model.by_type("IfcProject")[0].UnitsInContext
    units.Units = [unit for unit in units.Units if unit.UnitType != "LENGTHUNIT"]

    assert isinstance(extract_beam_span(model, beam), SpanUnavailable)


def test_quantity_length_is_not_a_span(ifc_path: Callable[[str], Path]) -> None:
    model = ifcopenshell.open(str(ifc_path("no_geometry")))
    beam = next(beam for beam in model.by_type("IfcBeam") if beam.Name == "B3")

    assert isinstance(extract_beam_span(model, beam), SpanUnavailable)


@pytest.mark.parametrize(
    "filename",
    [
        "classification__pass-a_required_facet_checks_all_parameters_as_normal.ifc",
        "classification__fail-a_required_classification_system_fails_if_no_match.ifc",
    ],
)
def test_ids_beam_has_no_derivable_span(filename: str) -> None:
    model = ifcopenshell.open(str(IDS_FIXTURES / filename))
    beam = model.by_id(11)

    assert beam.is_a("IfcBeam")
    assert isinstance(extract_beam_span(model, beam), SpanUnavailable)


@pytest.mark.parametrize(("offset_mm", "agrees"), [(0.5, True), (2.0, False)])
def test_axis_agreement_tolerance_is_one_millimetre_in_a_mm_file(
    ifc_path: Callable[[str], Path], offset_mm: float, agrees: bool
) -> None:
    model = ifcopenshell.open(str(ifc_path("weird_units")))
    beam = next(beam for beam in model.by_type("IfcBeam") if beam.Name == "B1")
    _add_axis(model, beam, ((0.0, 0.0, offset_mm), (0.0, 0.0, 6000.0 + offset_mm)))

    span = extract_beam_span(model, beam)
    assert isinstance(span, BeamSpan) == agrees, span


def test_curve2d_axis_lies_in_local_xy_plane(beam_model: tuple) -> None:
    """Revit and ArchiCAD export the Axis as Curve2D; z is 0 in the beam's local frame."""
    model, beam = beam_model
    _add_axis(model, beam, ((0.0, 0.0), (6.0, 0.0)))
    beam.Representation.Representations = beam.Representation.Representations[1:]

    _assert_span(extract_beam_span(model, beam), (0, 0, 2.75), (0, 6, 2.75), "axis")


def test_mapped_indexed_polycurve_axis_applies_the_mapping_target(beam_model: tuple) -> None:
    """Revit IFC4 wraps the Axis in an IfcMappedItem around a two-point IfcIndexedPolyCurve."""
    model, beam = beam_model
    ctx = model.by_type("IfcGeometricRepresentationContext", include_subtypes=False)[0]
    curve = model.create_entity(
        "IfcIndexedPolyCurve",
        model.create_entity("IfcCartesianPointList3D", ((0.0, 0.0, 6.0), (0.0, 0.0, 0.0))),
    )
    source = model.create_entity(
        "IfcRepresentationMap",
        model.create_entity("IfcAxis2Placement3D", model.create_entity("IfcCartesianPoint", (0.0, 0.0, 0.0))),
        model.create_entity("IfcShapeRepresentation", ctx, "Axis", "Curve3D", [curve]),
    )
    target = model.create_entity(
        "IfcCartesianTransformationOperator3D",
        None,
        None,
        model.create_entity("IfcCartesianPoint", (0.2, 0.1, 0.0)),
    )
    axis = model.create_entity(
        "IfcShapeRepresentation",
        ctx,
        "Axis",
        "MappedRepresentation",
        [model.create_entity("IfcMappedItem", source, target)],
    )
    beam.Representation.Representations = (*beam.Representation.Representations, axis)

    _assert_span(extract_beam_span(model, beam), (6, 0.2, 2.85), (0, 0.2, 2.85), "axis")


def test_brep_only_beam_names_the_body_kind(beam_model: tuple) -> None:
    model, beam = beam_model
    beam.Representation.Representations[0].RepresentationType = "Brep"

    span = extract_beam_span(model, beam)

    assert isinstance(span, SpanUnavailable) and "Brep" in span.reason


def test_mapped_axis_with_a_2d_target_is_unavailable_not_a_crash(beam_model: tuple) -> None:
    model, beam = beam_model
    ctx = model.by_type("IfcGeometricRepresentationContext", include_subtypes=False)[0]
    line = model.create_entity(
        "IfcPolyline", [model.create_entity("IfcCartesianPoint", p) for p in ((0.0, 0.0), (6.0, 0.0))]
    )
    source = model.create_entity(
        "IfcRepresentationMap",
        model.create_entity("IfcAxis2Placement2D", model.create_entity("IfcCartesianPoint", (0.0, 0.0))),
        model.create_entity("IfcShapeRepresentation", ctx, "Axis", "Curve2D", [line]),
    )
    target = model.create_entity(
        "IfcCartesianTransformationOperator2D",
        None,
        None,
        model.create_entity("IfcCartesianPoint", (0.0, 0.0)),
    )
    axis = model.create_entity(
        "IfcShapeRepresentation",
        ctx,
        "Axis",
        "MappedRepresentation",
        [model.create_entity("IfcMappedItem", source, target)],
    )
    beam.Representation.Representations = (axis,)

    assert isinstance(extract_beam_span(model, beam), SpanUnavailable)
