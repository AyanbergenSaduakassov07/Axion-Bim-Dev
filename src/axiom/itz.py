"""Draft project ИТЗ from the published Annex Д (LOD) and Annex Е (LOI)."""

from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass
from functools import cache
from itertools import chain
from typing import Literal

import yaml
from ifctester import ids
from pydantic import BaseModel, ConfigDict, Field

from axiom.standards import standards_root

SOURCE = "СП РК 1.02-114-2018"
IFC_VERSIONS = ("IFC2X3", "IFC4", "IFC4X3_ADD2")


class ItzLabels(BaseModel):
    ru: str
    kk: str | None = None


class CatalogueRow(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    table: str
    row: str
    sections: tuple[str, ...]
    lod: dict[str, str] = Field(default_factory=dict)
    properties: tuple[str, ...] = ()
    note: str | None = None
    entities: tuple[str, ...] = ()
    predefined_type: str | None = None
    ifc_versions: tuple[str, ...] = IFC_VERSIONS
    facets: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    inherits: tuple[str, ...] = ()

    @property
    def citation(self) -> str:
        return f"{SOURCE}, табл. {self.table}, {self.row}"


class ItzCatalogue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    document: Literal["СП РК 1.02-114-2018"]
    status: Literal["draft"]
    stages: dict[str, ItzLabels]
    loi_stages: tuple[str, ...]
    sections: dict[str, ItzLabels]
    object_types: dict[str, ItzLabels]
    rows: tuple[CatalogueRow, ...]


@cache
def load_catalogue() -> ItzCatalogue:
    path = standards_root() / "kz" / "itz-catalogue.yaml"
    return ItzCatalogue.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class ItzSpec:
    stage: str
    sections: tuple[str, ...]
    object_type: str
    rows: tuple[CatalogueRow, ...]
    checks: tuple[ids.Specification, ...]
    section_counts: dict[str, int]

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(row.citation for row in self.rows))


def build_itz(
    stage: str, sections: Iterable[str], object_type: str, extra: Iterable[ids.Specification] | None = None
) -> ItzSpec:
    """Select Annex rows and append caller-supplied, separately attributed IDS lines."""
    catalogue = load_catalogue()
    if stage not in catalogue.stages:
        raise ValueError(f"unknown ИТЗ stage: {stage}")
    if object_type not in catalogue.object_types:
        raise ValueError(f"unknown ИТЗ object type: {object_type}")
    selected = set(sections)
    if not selected:
        raise ValueError("select an ИТЗ section")
    if unknown := selected - catalogue.sections.keys():
        raise ValueError(f"unknown ИТЗ sections: {', '.join(sorted(unknown))}")
    ordered = tuple(section for section in catalogue.sections if section in selected)
    rows = tuple(
        row
        for row in catalogue.rows
        if selected.intersection(row.sections) and stage in (row.lod or catalogue.loi_stages)
    )
    groups = _group_rows(rows)
    counts = {
        section: sum(any(section in row.sections for row in group) for group in groups) for section in ordered
    }
    by_id = {row.id: row for row in rows}
    checks = tuple(_standard_check(group, by_id) for group in groups) + tuple(
        _project_check(line, index) for index, line in enumerate(extra or (), 1)
    )
    if not checks:
        raise ValueError("no IDS requirements for the selected ИТЗ scope")
    return ItzSpec(stage, ordered, object_type, rows, checks, counts)


def _group_rows(rows: tuple[CatalogueRow, ...]) -> tuple[list[CatalogueRow], ...]:
    groups: dict[tuple[tuple[str, ...], str | None, tuple[str, ...]], list[CatalogueRow]] = {}
    for row in rows:
        if row.entities:
            key = (row.entities, row.predefined_type, row.ifc_versions)
            groups.setdefault(key, []).append(row)
    return tuple(groups.values())


def _with_parents(row: CatalogueRow, by_id: dict[str, CatalogueRow]) -> Iterable[CatalogueRow]:
    for parent in row.inherits:
        yield from _with_parents(by_id[parent], by_id)
    yield row


def _one_of(values: tuple[str, ...]) -> str | ids.Restriction:
    if len(values) == 1:
        return values[0]
    return ids.Restriction(options={"enumeration": list(values)})


def _facet(mapping: str, instructions: str) -> ids.Facet:
    kind, *args = mapping.split()
    match kind, args:
        case "attribute", [name]:
            return ids.Attribute(name=name, instructions=instructions)
        case "material", []:
            return ids.Material(instructions=instructions)
        case "partOf", [relation, *entities] if entities:
            return ids.PartOf(name=_one_of(tuple(entities)), relation=relation, instructions=instructions)
        case "property", [pset, name, data_type]:
            return ids.Property(
                propertySet=pset, baseName=name, dataType=data_type, instructions=instructions
            )
        case _:
            raise ValueError(f"unknown catalogue facet {mapping!r}")


def _standard_check(group: list[CatalogueRow], by_id: dict[str, CatalogueRow]) -> ids.Specification:
    first = group[0]
    sources = tuple(
        dict.fromkeys(row.id for row in chain.from_iterable(_with_parents(r, by_id) for r in group))
    )
    citations = "; ".join(by_id[id_].citation for id_ in sources)
    requirements: dict[str, list[str]] = {}
    for id_ in sources:
        row = by_id[id_]
        for property_name, mappings in row.facets.items():
            for mapping in mappings:
                requirements.setdefault(mapping, []).append(f"{row.citation}, «{property_name}»")
    spec = ids.Specification(
        identifier=first.id,
        name=" / ".join(row.row for row in group),
        description=citations,
        instructions=citations,
        ifcVersion=list(first.ifc_versions),
    )
    spec.applicability.append(ids.Entity(name=_one_of(first.entities), predefinedType=first.predefined_type))
    spec.requirements.extend(_facet(mapping, "; ".join(refs)) for mapping, refs in requirements.items())
    return spec


def _project_check(line: ids.Specification, index: int) -> ids.Specification:
    result = deepcopy(line)
    result.identifier = f"ITZ-PROJECT-{index}"
    source = f"ИТЗ заказчика, требование {index} ({SOURCE}, пп. 7.4, 7.7)"
    result.instructions = f"{source}. {line.instructions}" if line.instructions else source
    return result


def itz_to_ids(spec: ItzSpec) -> bytes:
    """Serialize the alphanumeric subset as IDS 1.0."""
    document = ids.Ids(
        title=f"Axiom KZ: базовый LOI по {SOURCE} (draft)",
        description=f"{SOURCE}, п. 7.7, Приложение Е. {spec.object_type}: {', '.join(spec.sections)}.",
        milestone=spec.stage,
    )
    document.specifications.extend(spec.checks)
    return document.to_string().encode("utf-8")
