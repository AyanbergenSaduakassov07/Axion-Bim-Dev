"""Generate a deterministic IFC4 envelope from a concept brief."""

from dataclasses import dataclass
from uuid import UUID, uuid5

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.project
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.unit
import ifcopenshell.guid
import numpy as np

GENERATOR_VERSION = "concept-v1"
ASSUMPTIONS: tuple[str, ...] = (
    "One storey with a rectangular footprint.",
    "No openings or roof.",
    "Material not specified.",
    "Slab sits below floor level (top of slab at 0.0 m).",
)

_GUID_NAMESPACE = UUID("a19d5b35-557a-4ba3-8953-1acaf35bb50c")
_TIMESTAMP = "2026-01-01T00:00:00"


@dataclass(frozen=True)
class ConceptBriefV1:
    name: str
    length_m: float
    width_m: float
    wall_height_m: float
    wall_thickness_m: float
    slab_thickness_m: float

    def validate(self) -> None:
        if not isinstance(self.name, str) or not 1 <= len(self.name.strip()) <= 80:
            raise ValueError("name must have 1 to 80 characters after stripping whitespace")
        for field, low, high in (
            ("length_m", 2.0, 100.0),
            ("width_m", 2.0, 100.0),
            ("wall_height_m", 2.0, 10.0),
            ("wall_thickness_m", 0.05, 1.0),
            ("slab_thickness_m", 0.05, 1.0),
        ):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"{field} must be a finite number between {low} and {high}")
        for field in ("length_m", "width_m"):
            if getattr(self, field) <= 2 * self.wall_thickness_m:
                raise ValueError(f"{field} must leave a positive interior dimension")


def generate_ifc(brief: ConceptBriefV1) -> bytes:
    brief.validate()
    model, body, storey = _create_spatial_model(brief.name)
    walls = [
        ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcWall", predefined_type="SOLIDWALL", name=name
        )
        for name in ("Wall S", "Wall N", "Wall W", "Wall E")
    ]
    slab = ifcopenshell.api.root.create_entity(
        model, ifc_class="IfcSlab", predefined_type="FLOOR", name="Slab"
    )
    elements = [*walls, slab]
    containment = ifcopenshell.api.spatial.assign_container(
        model, products=elements, relating_structure=storey
    )
    # The API orders this IFC SET through a Python set. Use creation order in STEP.
    containment.RelatedElements = elements

    _add_envelope_geometry(model, body, brief, walls, slab)
    _assign_global_ids(model, brief.name)
    model.header.file_name.time_stamp = _TIMESTAMP
    return model.to_string().encode("utf-8")


def _create_spatial_model(
    name: str,
) -> tuple[ifcopenshell.file, ifcopenshell.entity_instance, ifcopenshell.entity_instance]:
    model = ifcopenshell.api.project.create_file(version="IFC4")
    project = ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name=name)
    project.Description = " ".join(("Concept only — not for construction.", *ASSUMPTIONS))
    units = [
        ifcopenshell.api.unit.add_si_unit(model, unit_type=unit_type)
        for unit_type in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")
    ]
    assignment = ifcopenshell.api.unit.assign_unit(model, units=units)
    # Preserve STEP order after the API collects the units in a set.
    assignment.Units = units
    context = ifcopenshell.api.context.add_context(model, context_type="Model")
    body = ifcopenshell.api.context.add_context(
        model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=context
    )
    site = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSite", name="Site")
    building = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuilding", name="Building")
    storey = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingStorey", name="Level 0")
    storey.Elevation = 0.0
    for parent, child in ((project, site), (site, building), (building, storey)):
        ifcopenshell.api.aggregate.assign_object(model, products=[child], relating_object=parent)
        ifcopenshell.api.geometry.edit_object_placement(model, product=child)
    return model, body, storey


def _add_envelope_geometry(
    model: ifcopenshell.file,
    body: ifcopenshell.entity_instance,
    brief: ConceptBriefV1,
    walls: list[ifcopenshell.entity_instance],
    slab: ifcopenshell.entity_instance,
) -> None:
    length, width, thickness = brief.length_m, brief.width_m, brief.wall_thickness_m
    side_length = width - 2 * thickness
    for wall, (x, y, run, along_y) in zip(
        walls,
        (
            (0, 0, length, False),
            (0, width - thickness, length, False),
            (thickness, thickness, side_length, True),
            (length, thickness, side_length, True),
        ),
        strict=True,
    ):
        matrix = np.eye(4)
        matrix[:3, 3] = (x, y, 0)
        if along_y:
            # With local X along +Y, the wall thickness extends toward -X.
            matrix[:2, :2] = ((0, -1), (1, 0))
        representation = ifcopenshell.api.geometry.add_wall_representation(
            model, context=body, length=run, height=brief.wall_height_m, thickness=thickness
        )
        ifcopenshell.api.geometry.assign_representation(model, product=wall, representation=representation)
        ifcopenshell.api.geometry.edit_object_placement(model, product=wall, matrix=matrix)

    profile = model.create_entity(
        "IfcRectangleProfileDef", ProfileType="AREA", XDim=float(length), YDim=float(width)
    )
    representation = ifcopenshell.api.geometry.add_profile_representation(
        model, context=body, profile=profile, depth=brief.slab_thickness_m
    )
    matrix = np.eye(4)
    matrix[:3, 3] = (length / 2, width / 2, -brief.slab_thickness_m)
    ifcopenshell.api.geometry.assign_representation(model, product=slab, representation=representation)
    ifcopenshell.api.geometry.edit_object_placement(model, product=slab, matrix=matrix)


def _assign_global_ids(model: ifcopenshell.file, name: str) -> None:
    namespace = uuid5(_GUID_NAMESPACE, name)
    for entity in model.by_type("IfcRoot"):
        label = entity.RelatingObject.is_a() if entity.is_a("IfcRelAggregates") else entity.Name
        key = f"{entity.is_a()}:{label}"
        entity.GlobalId = ifcopenshell.guid.compress(uuid5(namespace, key).hex)
