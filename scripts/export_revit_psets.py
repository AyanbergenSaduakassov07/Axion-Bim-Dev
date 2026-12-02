"""Write a Revit IFC exporter user-defined property set file for each standards pack.

Run: uv run python scripts/export_revit_psets.py
Output: standards/<pack path>/revit-user-psets.txt, one per pack that has IDS property requirements.
The file is regenerated from the IDS; never edit it by hand (tests/test_revit_psets.py guards drift).
"""

import logging
import sys
from collections import defaultdict
from pathlib import Path

import yaml
from ifctester import ids
from ifctester.facet import Entity, Property

ROOT = Path(__file__).resolve().parents[1]
STANDARDS = ROOT / "standards"
OUT_NAME = "revit-user-psets.txt"
log = logging.getLogger(__name__)

# IFC measure → Revit IFC exporter data type (revit-ifc "User Defined PropertySet" types).
REVIT_TYPES = {
    "IFCBOOLEAN": "Boolean",
    "IFCLOGICAL": "Logical",
    "IFCLABEL": "Label",
    "IFCTEXT": "Text",
    "IFCIDENTIFIER": "Identifier",
    "IFCINTEGER": "Integer",
    "IFCREAL": "Real",
    "IFCCOUNTMEASURE": "Count",
    "IFCLENGTHMEASURE": "Length",
    "IFCPOSITIVELENGTHMEASURE": "PositiveLength",
    "IFCAREAMEASURE": "Area",
    "IFCVOLUMEMEASURE": "Volume",
    "IFCPLANEANGLEMEASURE": "PlaneAngle",
    "IFCPRESSUREMEASURE": "Pressure",
    "IFCPOWERMEASURE": "Power",
    "IFCRATIOMEASURE": "Ratio",
    "IFCTHERMALTRANSMITTANCEMEASURE": "ThermalTransmittance",
    "IFCVOLUMETRICFLOWRATEMEASURE": "VolumetricFlowRate",
}

HEADER = """# Revit IFC exporter user-defined property sets from {ids} (scripts/export_revit_psets.py).
# Do not edit by hand. Load in Revit: Export IFC > Modify setup > Property Sets >
# "Export user defined property sets" and select this file. Create a Revit shared parameter with
# each property name below (same spelling, Revit type in brackets) on the listed categories.
# Format (revit-ifc): PropertySet: <name> <I|T> <IFC classes>, then <property> TAB <data type>.
"""


def _entities(spec: ids.Specification) -> list[str]:
    """IFC class names in the applicability, in IFC casing (IFCPIPESEGMENT → IfcPipeSegment is not derivable
    from upper case, so the exporter's case-insensitive match takes the upper-case name as written)."""
    names: list[str] = []
    for facet in spec.applicability:
        if not isinstance(facet, Entity):
            continue
        name = facet.name
        options = name.options.get("enumeration", []) if hasattr(name, "options") else [name]
        names.extend(str(n) for n in options)
    return names


def collect(ids_path: Path) -> dict[tuple[str, str], tuple[set[str], dict[str, str]]]:
    """(pset, I|T) → (IFC classes, {property: Revit type}) for every IDS property requirement."""
    out: dict[tuple[str, str], tuple[set[str], dict[str, str]]] = defaultdict(lambda: (set(), {}))
    for spec in ids.open(str(ids_path)).specifications:
        for req in spec.requirements:
            if not isinstance(req, Property):
                continue
            if not isinstance(req.propertySet, str) or not isinstance(req.baseName, str):
                raise ValueError(f"{ids_path.name}: {spec.name}: pattern property names cannot be mapped")
            dtype = (req.dataType or "IFCLABEL").upper()
            if dtype not in REVIT_TYPES:
                raise ValueError(
                    f"{ids_path.name}: {req.propertySet}.{req.baseName}: no Revit type for {dtype}"
                )
            # A *TypeCommon set lives on the type object; the exporter needs the type class.
            is_type = req.propertySet.endswith("TypeCommon")
            classes, props = out[(req.propertySet, "T" if is_type else "I")]
            classes.update(f"{e}TYPE" if is_type else e for e in _entities(spec))
            props[req.baseName] = REVIT_TYPES[dtype]
    return out


def render(ids_names: list[str], sets: dict[tuple[str, str], tuple[set[str], dict[str, str]]]) -> str:
    lines = [HEADER.format(ids=", ".join(ids_names))]
    for (pset, level), (classes, props) in sorted(sets.items()):
        lines.append(f"PropertySet:\t{pset}\t{level}\t{','.join(sorted(classes))}")
        lines.extend(f"\t{name}\t{dtype}" for name, dtype in sorted(props.items()))
        lines.append("")
    return "\n".join(lines)


def build() -> dict[Path, str]:
    """Output path → file text for every pack with IDS property requirements."""
    index = yaml.safe_load((STANDARDS / "index.yaml").read_text(encoding="utf-8"))
    files: dict[Path, str] = {}
    for pack in index["packs"]:
        folder = STANDARDS / pack["path"]
        sets: dict[tuple[str, str], tuple[set[str], dict[str, str]]] = defaultdict(lambda: (set(), {}))
        for name in pack.get("ids", []):
            for key, (classes, props) in collect(folder / name).items():
                sets[key][0].update(classes)
                sets[key][1].update(props)
        if sets:
            files[folder / OUT_NAME] = render(pack["ids"], sets)
    return files


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for path, text in build().items():
        path.write_text(text, encoding="utf-8")
        log.info("wrote %s", path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
