"""COBie 2.4 handover tables and quality checks from IFC."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

import ifcopenshell
from ifcopenshell import entity_instance
from ifcopenshell.util.classification import get_references
from ifcopenshell.util.element import (
    get_aggregate,
    get_container,
    get_grouped_by,
    get_psets,
    get_referenced_structures,
    get_type,
)
from ifcopenshell.util.unit import get_full_unit_name
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from axiom.csv_safe import csv_safe

MISSING = "n/a"
BASE = "Name CreatedBy CreatedOn"
CATEGORY = f"{BASE} Category"
EXTERNAL = "ExtSystem ExtObject ExtIdentifier"
TYPE_HANDOVER = (
    "AssetType Manufacturer ModelNumber WarrantyGuarantorParts WarrantyDurationParts "
    "WarrantyGuarantorLabor WarrantyDurationLabor WarrantyDurationUnit"
)
COMPONENT_HANDOVER = "SerialNumber InstallationDate WarrantyStartDate"

# Spreadsheet headers and required values: NBIMS-US V3 §4.2 COBie 2.4, Annex A.
# The worksheet template abbreviates ExternalSystem/Object/Identifier outside Facility.
COLUMNS = {
    "Instruction": "Title Version Release Status Region",
    "Contact": (
        f"Email CreatedBy CreatedOn Category Company Phone {EXTERNAL} Department OrganizationCode "
        "GivenName FamilyName Street PostalBox Town StateRegion PostalCode Country"
    ),
    "Facility": (
        f"{CATEGORY} ProjectName SiteName LinearUnits AreaUnits VolumeUnits CurrencyUnit AreaMeasurement "
        "ExternalSystem ExternalProjectObject ExternalProjectIdentifier ExternalSiteObject "
        "ExternalSiteIdentifier ExternalFacilityObject ExternalFacilityIdentifier Description "
        "ProjectDescription SiteDescription Phase"
    ),
    "Floor": f"{CATEGORY} {EXTERNAL} Description Elevation Height",
    "Space": f"{CATEGORY} FloorName Description {EXTERNAL} RoomTag UsableHeight GrossArea NetArea",
    "Zone": f"{CATEGORY} SpaceNames {EXTERNAL} Description",
    "Type": (
        f"{CATEGORY} Description {TYPE_HANDOVER} {EXTERNAL} ReplacementCost ExpectedLife DurationUnit "
        "WarrantyDescription NominalLength NominalWidth NominalHeight ModelReference Shape Size Color "
        "Finish Grade Material Constituents Features AccessibilityPerformance CodePerformance "
        "SustainabilityPerformance"
    ),
    "Component": (
        f"{BASE} TypeName Space Description {EXTERNAL} {COMPONENT_HANDOVER} TagNumber BarCode AssetIdentifier"
    ),
    "System": f"{CATEGORY} ComponentNames {EXTERNAL} Description",
    "Assembly": f"{BASE} SheetName ParentName ChildNames AssemblyType {EXTERNAL} Description",
    "Connection": (
        f"{BASE} ConnectionType SheetName RowName1 RowName2 RealizingElement PortName1 PortName2 "
        f"{EXTERNAL} Description"
    ),
    "Spare": f"{CATEGORY} TypeName Suppliers {EXTERNAL} Description SetNumber PartNumber",
    "Resource": f"{CATEGORY} {EXTERNAL} Description",
    "Job": (
        f"{CATEGORY} Status TypeName Description Duration DurationUnit Start TaskStartUnit Frequency "
        f"FrequencyUnit {EXTERNAL} TaskNumber Priors ResourceNames"
    ),
    "Impact": (
        f"{BASE} ImpactType ImpactStage SheetName RowName Value ImpactUnit LeadInTime Duration "
        f"LeadOutTime {EXTERNAL} Description"
    ),
    "Document": (
        f"{CATEGORY} ApprovalBy Stage SheetName RowName Directory File {EXTERNAL} Description Reference"
    ),
    "Attribute": f"{CATEGORY} SheetName RowName Value Unit {EXTERNAL} Description AllowedValues",
    "Coordinate": (
        f"{CATEGORY} SheetName RowName CoordinateXAxis CoordinateYAxis CoordinateZAxis {EXTERNAL} "
        "ClockwiseRotation ElevationalRotation YawRotation"
    ),
    "Issue": (
        f"{BASE} Type Risk Chance Impact SheetName1 RowName1 SheetName2 RowName2 "
        f"Description Owner Mitigation {EXTERNAL}"
    ),
    "PickLists": (
        "ApprovalBy AreaUnit AssetType Category-Facility Category-Space Category-Element Category-Product "
        "Category-Role CoordinateSheet ConnectionType CoordinateType DocumentType DurationUnit FloorType "
        "IssueCategory IssueChance IssueImpact IssueRisk JobStatusType JobType objAttribute objAttributeType "
        "objComponent objConnection objContact objCoordinate objDocument objFacility objFloor objIssue "
        "objJob objProject objResource objSite objSpace objSpare objSystem objType objWarranty objZone "
        "ResourceType SheetType SpareType StageType ZoneType LinearUnit VolumeUnit CostUnit AssemblyType "
        "ImpactType ImpactStage ImpactUnit objAssembly objImpact"
    ),
}
REQUIRED = {
    "Contact": "Email CreatedBy CreatedOn Category Company Phone",
    "Facility": (
        f"{CATEGORY} ProjectName SiteName LinearUnits AreaUnits VolumeUnits CurrencyUnit AreaMeasurement"
    ),
    "Floor": CATEGORY,
    "Space": f"{CATEGORY} FloorName Description",
    "Zone": f"{CATEGORY} SpaceNames",
    "Type": f"{CATEGORY} Description {TYPE_HANDOVER} NominalLength NominalWidth NominalHeight",
    "Component": f"{BASE} TypeName Space Description {COMPONENT_HANDOVER}",
    "System": f"{CATEGORY} ComponentNames",
}
# COBie 2.4 needs at least one row on these sheets; an empty one is flagged, not passed silently.
REQUIRED_SHEETS = frozenset({"Contact", "Facility", "Floor"})
REFERENCES = {
    "Space": {"FloorName": "Floor"},
    "Component": {"TypeName": "Type", "Space": "Space"},
    "Zone": {"SpaceNames": "Space"},
    "System": {"ComponentNames": "Component"},
}
QC_COUNTERS = ("missing_required_cells", "required_sheet_empty", "duplicate_names", "broken_references")
Row = dict[str, str | int | float | None]
Summary = dict[str, dict[str, int]]
SheetRows = list[list[str | int | float]]


def _cell(value: object) -> str | int | float:
    if isinstance(value, str):
        value = value.strip()
        if not value or value.lower() == MISSING:
            return MISSING
        # IFC text can be opened directly in a spreadsheet.
        if value.startswith(("=", "+", "-", "@")):
            return "'" + value
        return value
    return value if isinstance(value, (int, float)) else MISSING


def _names(entities: list[entity_instance]) -> dict[entity_instance, str | None]:
    raw = {entity: (entity.Name or "").strip() for entity in entities}
    counts = Counter(name.casefold() for name in raw.values())
    used = set(counts)
    names = {}
    for entity, original in raw.items():
        name = original
        if not name or name.lower() == MISSING:
            names[entity] = None
            continue
        if counts[name.casefold()] > 1:
            name = f"{name} [{entity.id()}]"
            while name.casefold() in used:
                name += "_"
            used.add(name.casefold())
        names[entity] = name
    return names


def _author(history: entity_instance | None) -> str | None:
    actor = getattr(history, "OwningUser", None)
    return next(iter(_contact_values(actor, "ElectronicMailAddresses")), None)


def _addresses(actor: entity_instance | None) -> tuple[entity_instance, ...]:
    people = (actor.ThePerson, actor.TheOrganization) if actor else ()
    return tuple(address for person in people for address in (getattr(person, "Addresses", None) or ()))


def _contact_values(actor: entity_instance | None, field: str) -> tuple[str, ...]:
    return tuple(
        value.strip()
        for address in _addresses(actor)
        for value in (getattr(address, field, None) or ())
        if value.strip() and value.strip().lower() != MISSING
    )


def _created_on(history: entity_instance | None) -> str | None:
    timestamp = getattr(history, "CreationDate", None)
    if timestamp is None:
        return None
    try:
        return datetime.fromtimestamp(timestamp, UTC).isoformat(timespec="seconds")[:19]
    except (OverflowError, OSError, ValueError):
        return None


def _contacts(model: ifcopenshell.file) -> list[Row]:
    histories = {}
    for history in model.by_type("IfcOwnerHistory"):
        histories.setdefault(history.OwningUser, history)
    rows: dict[str, Row] = {}
    for actor in model.by_type("IfcPersonAndOrganization"):
        person, organization = actor.ThePerson, actor.TheOrganization
        history = histories.get(actor)
        postal = next((address for address in _addresses(actor) if address.is_a("IfcPostalAddress")), None)
        roles = actor.Roles or getattr(person, "Roles", None) or getattr(organization, "Roles", None) or ()
        for email in _contact_values(actor, "ElectronicMailAddresses"):
            rows.setdefault(
                email.casefold(),
                {
                    "Email": email,
                    "CreatedBy": _author(history),
                    "CreatedOn": _created_on(history),
                    "Category": roles[0].UserDefinedRole or roles[0].Role if roles else None,
                    "Company": getattr(organization, "Name", None),
                    "Phone": next(iter(_contact_values(actor, "TelephoneNumbers")), None),
                    "ExtSystem": _application(history),
                    "ExtObject": actor.is_a(),
                    "ExtIdentifier": _identification(person),
                    "Department": getattr(postal, "InternalLocation", None),
                    "OrganizationCode": _identification(organization),
                    "GivenName": getattr(person, "GivenName", None),
                    "FamilyName": getattr(person, "FamilyName", None),
                    "Street": ", ".join(getattr(postal, "AddressLines", None) or ()),
                    "PostalBox": getattr(postal, "PostalBox", None),
                    "Town": getattr(postal, "Town", None),
                    "StateRegion": getattr(postal, "Region", None),
                    "PostalCode": getattr(postal, "PostalCode", None),
                    "Country": getattr(postal, "Country", None),
                },
            )
    return list(rows.values())


def _identification(entity: entity_instance | None) -> str | None:
    return getattr(entity, "Identification", None) or getattr(entity, "Id", None)  # IFC2X3


def _application(history: entity_instance | None) -> str | None:
    return getattr(getattr(history, "OwningApplication", None), "ApplicationFullName", None)


def _row(entity: entity_instance, name: str | None, emails: dict[str, str]) -> Row:
    owner = entity.OwnerHistory
    return {
        "Name": name,
        # Keep the original name for QC after export names are made unique.
        "_source_name": entity.Name,
        "CreatedBy": emails.get((_author(owner) or "").casefold()),
        "CreatedOn": _created_on(owner),
        "Description": entity.Description or getattr(entity, "LongName", None),
        "ExtSystem": _application(owner),
        "ExtObject": entity.is_a(),
        "ExtIdentifier": entity.GlobalId,
    }


def _category(entity: entity_instance) -> str | None:
    codes = {
        code
        for ref in get_references(entity)
        if (code := _identification(ref) or getattr(ref, "ItemReference", None) or ref.Name)
    }
    return ", ".join(sorted(codes)) or None


def _ancestor(entity: entity_instance, ifc_class: str) -> entity_instance | None:
    seen = {entity}
    while (entity := get_aggregate(entity)) is not None and entity not in seen:
        if entity.is_a(ifc_class):
            return entity
        seen.add(entity)
    return None


def _project_units(project: entity_instance | None) -> Row:
    assignment = getattr(project, "UnitsInContext", None)
    units = getattr(assignment, "Units", None) or ()
    columns = {"LENGTHUNIT": "LinearUnits", "AREAUNIT": "AreaUnits", "VOLUMEUNIT": "VolumeUnits"}
    return {
        columns[unit.UnitType]: _unit_name(unit)
        for unit in units
        if getattr(unit, "UnitType", None) in columns
    } | {
        "CurrencyUnit": next((unit.Currency for unit in units if unit.is_a("IfcMonetaryUnit")), None),
    }


def _unit_name(unit: entity_instance) -> str | None:
    if not (name := getattr(unit, "Name", None)):
        return None
    if unit.is_a("IfcSIUnit"):
        dimension, separator, base = name.rpartition("_")
        measure = f"{unit.Prefix or ''}{base}".lower().removesuffix("metre") + "meters"
        return f"{dimension.lower()} {measure}" if separator else measure
    words = get_full_unit_name(unit).lower().replace("_", " ").split()
    if words:
        words[-1] = {"foot": "feet", "inch": "inches"}.get(words[-1], words[-1])
    return " ".join(words)


def _measurement_method(building: entity_instance) -> str | None:
    methods = {
        definition.MethodOfMeasurement
        for relation in building.IsDefinedBy
        if (definition := getattr(relation, "RelatingPropertyDefinition", None))
        and isinstance(definition, entity_instance)
        and definition.is_a("IfcElementQuantity")
        and definition.MethodOfMeasurement
    }
    return next(iter(methods)) if len(methods) == 1 else None


def _facility(building: entity_instance, name: str | None, emails: dict[str, str]) -> Row:
    project = _ancestor(building, "IfcProject")
    site = _ancestor(building, "IfcSite")
    row = _row(building, name, emails)
    return {
        **row,
        **_project_units(project),
        "Category": _category(building),
        "ProjectName": getattr(project, "Name", None),
        "SiteName": getattr(site, "Name", None),
        "AreaMeasurement": _measurement_method(building),
        "ExternalSystem": row["ExtSystem"],
        "ExternalProjectObject": project.is_a() if project else None,
        "ExternalProjectIdentifier": getattr(project, "GlobalId", None),
        "ExternalSiteObject": site.is_a() if site else None,
        "ExternalSiteIdentifier": getattr(site, "GlobalId", None),
        "ExternalFacilityObject": row["ExtObject"],
        "ExternalFacilityIdentifier": row["ExtIdentifier"],
        "ProjectDescription": getattr(project, "Description", None) or getattr(project, "LongName", None),
        "SiteDescription": getattr(site, "Description", None) or getattr(site, "LongName", None),
        "Phase": getattr(project, "Phase", None),
    }


def _floor(floor: entity_instance, name: str | None, emails: dict[str, str]) -> Row:
    quantity = get_psets(floor, qtos_only=True).get("Qto_BuildingStoreyBaseQuantities", {})
    return {
        **_row(floor, name, emails),
        "Category": _category(floor),
        "Elevation": floor.Elevation,
        "Height": quantity.get("Height"),
    }


def _space(space: entity_instance, row: Row, floors: dict[entity_instance, str | None]) -> Row:
    psets = get_psets(space)
    quantities = psets.get("Qto_SpaceBaseQuantities", psets.get("BaseQuantities", {}))
    return {
        **row,
        "Category": _category(space),
        "FloorName": floors.get(_ancestor(space, "IfcBuildingStorey")),
        "RoomTag": psets.get("Pset_SpaceCommon", {}).get("Reference"),
        "UsableHeight": quantities.get("FinishCeilingHeight"),
        "GrossArea": quantities.get("GrossFloorArea"),
        "NetArea": quantities.get("NetFloorArea"),
    }


def _type(entity: entity_instance, row: Row, emails: dict[str, str]) -> Row:
    psets = get_psets(entity, psets_only=True)
    manufacturer = psets.get("Pset_ManufacturerTypeInformation", {})
    properties = {
        field: value
        for name in ("COBie_Asset", "COBie_Warranty", "COBie_EconomicImpactValues", "COBie_Specification")
        for field, value in psets.get(name, {}).items()
        if field in COLUMNS["Type"].split() and field not in row and isinstance(value, (str, int, float))
    }
    for field in ("Manufacturer", "WarrantyGuarantorParts", "WarrantyGuarantorLabor"):
        value = properties.get(field, manufacturer.get(field))
        properties[field] = emails.get(value.strip().casefold()) if isinstance(value, str) else None
    return {
        **row,
        "Category": _category(entity),
        "ModelNumber": manufacturer.get("ModelNumber") or manufacturer.get("ModelLabel"),
        "ModelReference": manufacturer.get("ModelReference"),
        **properties,
    }


def _component(
    element: entity_instance,
    row: Row,
    type_name: str | None,
    spaces: dict[entity_instance, str | None],
) -> Row:
    space = get_container(element, ifc_class="IfcSpace")
    if space is None:
        referenced = {item for item in get_referenced_structures(element) if item in spaces}
        if len(referenced) == 1:
            space = next(iter(referenced))
    psets = get_psets(element, psets_only=True, should_inherit=False)
    occurrence = psets.get("Pset_ManufacturerOccurrence", {})
    asset = psets.get("Pset_Asset", {})
    cobie = psets.get("COBie_Component", {})
    warranty = psets.get("Pset_Warranty", {})
    return {
        **row,
        "TypeName": type_name,
        "Space": spaces.get(space),
        "SerialNumber": occurrence.get("SerialNumber"),
        "InstallationDate": cobie.get("StartDate") or occurrence.get("InstallationDate"),
        "WarrantyStartDate": cobie.get("WarrantyStartDate") or warranty.get("WarrantyStartDate"),
        "TagNumber": cobie.get("TagNumber") or element.Tag,
        "BarCode": cobie.get("BarCode") or occurrence.get("BarCode"),
        "AssetIdentifier": cobie.get("AssetIdentifier") or asset.get("AssetIdentifier"),
    }


def _group_rows(
    groups: dict[entity_instance, str | None],
    members: dict[entity_instance, str | None],
    column: str,
    emails: dict[str, str],
) -> list[Row]:
    rows = []
    for group, name in groups.items():
        row = {**_row(group, name, emails), "Category": _category(group)}
        related = set(get_grouped_by(group, is_recursive=False))
        names = [members[member] for member in sorted(related.intersection(members), key=lambda e: e.id())]
        # COBie 2.4 uses a separate row for each member.
        rows.extend({**row, column: member} for member in names or (None,))
    return rows


def build_rows(model: ifcopenshell.file) -> dict[str, list[Row]]:
    contacts = _contacts(model)
    emails = {str(row["Email"]).casefold(): str(row["Email"]) for row in contacts}
    buildings = _names(model.by_type("IfcBuilding"))
    floors = _names(model.by_type("IfcBuildingStorey"))
    spaces = _names(model.by_type("IfcSpace"))
    types = _names(model.by_type("IfcTypeObject"))
    typed = {element: kind for element in model.by_type("IfcElement") if (kind := get_type(element)) in types}
    components = _names(list(typed))
    systems = [system for system in model.by_type("IfcSystem") if not system.is_a("IfcZone")]
    return {
        "Contact": contacts,
        "Facility": [_facility(building, name, emails) for building, name in buildings.items()],
        "Floor": [_floor(floor, name, emails) for floor, name in floors.items()],
        "Space": [_space(space, _row(space, name, emails), floors) for space, name in spaces.items()],
        "Zone": _group_rows(_names(model.by_type("IfcZone")), spaces, "SpaceNames", emails),
        "Type": [_type(kind, _row(kind, name, emails), emails) for kind, name in types.items()],
        "Component": [
            _component(element, _row(element, name, emails), types[typed[element]], spaces)
            for element, name in components.items()
        ],
        "System": _group_rows(_names(systems), components, "ComponentNames", emails),
    }


def _filled_names(value: object, *, multiple: bool = False) -> Iterator[str]:
    if value is None:
        return
    text = str(value)
    for part in text.split(",") if multiple else (text,):
        name = part.strip()
        if name and name.lower() != MISSING:
            yield name


def _prepare_sheets(tables: dict[str, list[Row]]) -> tuple[dict[str, SheetRows], Summary]:
    keys = {"Contact": "Email", "Floor": "Name", "Space": "Name", "Type": "Name", "Component": "Name"}
    targets = {
        sheet: {name for row in tables.get(sheet, []) for name in _filled_names(row.get(key))}
        for sheet, key in keys.items()
    }
    sheets: dict[str, SheetRows] = {}
    summary: Summary = {}
    for sheet, columns in COLUMNS.items():
        headers = columns.split()
        source_rows = tables.get(sheet, [])
        rows = [[_cell(row.get(column)) for column in headers] for row in source_rows]
        required = [headers.index(column) for column in REQUIRED.get(sheet, "").split()]
        names = []
        if "Name" in headers and sheet not in {"Zone", "System"}:
            names = [
                name.casefold()
                for row in source_rows
                for name in _filled_names(row.get("_source_name", row.get("Name")))
            ]
        references = REFERENCES.get(sheet, {})
        if "CreatedBy" in headers:
            references = {**references, "CreatedBy": "Contact"}
        broken_references = 0
        for column, target in references.items():
            known_names = targets[target]
            multiple = column == "Space"
            broken_references += sum(
                any(name not in known_names for name in _filled_names(row.get(column), multiple=multiple))
                for row in source_rows
            )
        summary[sheet] = {
            "rows": len(rows),
            "missing_required_cells": sum(row[index] == MISSING for row in rows for index in required),
            "required_sheet_empty": int(sheet in REQUIRED_SHEETS and not rows),
            "duplicate_names": len(names) - len(set(names)),
            "broken_references": broken_references,
        }
        sheets[sheet] = [headers, *rows]
    return sheets, summary


def qc_failures(summary: Summary) -> int:
    """Return the total number of missing-data and integrity failures."""
    return sum(counts.get(counter, 0) for counts in summary.values() for counter in QC_COUNTERS)


def _write_csv(output: io.BytesIO, sheets: dict[str, SheetRows], summary: Summary) -> None:
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for sheet, rows in sheets.items():
            buffer = io.StringIO(newline="")
            csv.writer(buffer).writerows([csv_safe(v) for v in row] for row in rows)
            archive.writestr(f"{sheet}.csv", buffer.getvalue().encode("utf-8-sig"))  # Excel needs the BOM
        archive.writestr("summary.json", json.dumps(summary, indent=2) + "\n")


def _write_xlsx(output: io.BytesIO, sheets: dict[str, SheetRows], summary: Summary) -> None:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for sheet, rows in sheets.items():
        worksheet = workbook.create_sheet(sheet)
        for row_number, row in enumerate(rows, start=1):
            for column, raw in enumerate(row, start=1):
                # XML 1.0 forbids control characters; IFC text may carry them.
                value = ILLEGAL_CHARACTERS_RE.sub("", raw) if isinstance(raw, str) else raw
                cell = worksheet.cell(row_number, column, value)
                # IFC strings such as "#N/A" must stay text.
                if isinstance(value, str):
                    cell.data_type = "s"

    worksheet = workbook.create_sheet("Summary")
    columns = ("rows", *QC_COUNTERS)
    worksheet.append(("sheet", *columns))
    for sheet, counts in summary.items():
        worksheet.append((sheet, *(counts[column] for column in columns)))
    workbook.save(output)


def export_cobie(path: Path, format: Literal["csv", "xlsx"] = "csv") -> tuple[bytes, Summary]:
    """Return the COBie file and its per-sheet quality check counts."""
    try:
        model = ifcopenshell.open(path, format=".ifc")
    except ifcopenshell.Error as error:
        raise ValueError("could not open the IFC file") from error
    sheets, summary = _prepare_sheets(build_rows(model))
    output = io.BytesIO()
    writer = _write_xlsx if format == "xlsx" else _write_csv
    writer(output, sheets, summary)
    return output.getvalue(), summary
