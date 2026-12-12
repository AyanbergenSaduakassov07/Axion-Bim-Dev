"""Rule origins describe scope; referencing an IFC attribute is not a design-code claim."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class RuleSource:
    kind: Literal["ifc_spec", "ids", "project_rule", "heuristic", "unknown"] = "unknown"
    reference: str | None = None
    edition: str | None = None
    clause: str | None = None
    uri: str | None = None
    obligation: int | None = None  # k_r stated by the source (credibility plan §2.2); None = by kind
    # design-code rules stay "draft" until a KZ specialist checks the clause mapping (P25 exit gate 6, G-10)
    review: Literal["draft", "specialist_reviewed"] | None = None


# These are Axiom's information requirements unless explicitly identified otherwise.
DECLARATIONS = {
    "GEO-001": ("project_rule", "Axiom representation presence policy", ("Representation",)),
    "GEO-002": (
        "ifc_spec",
        "IfcRoot.GlobalId uniqueness; extracted elements and spatial nodes",
        ("GlobalId",),
    ),
    "GEO-003": ("heuristic", "Axiom placement-outlier thresholds", ("origin_m",)),
    "SPA-001": ("project_rule", "Axiom spatial containment policy", ("spatial", "container_global_id")),
    "SPA-002": ("project_rule", "Axiom storey name/elevation uniqueness", ("spatial",)),
    "MAT-001": ("project_rule", "Axiom named material requirement", ("materials",)),
    "MET-001": ("project_rule", "Axiom element name requirement", ("Name",)),
    "CLS-001": ("project_rule", "Axiom classification presence recommendation", ("classifications",)),
    "QTO-001": ("project_rule", "Axiom non-zero base quantity requirement", ("quantities",)),
    "QTO-003": (
        "heuristic",
        "Axiom dimensional base quantity plausibility heuristic",
        ("quantities", "IfcShapeRepresentation.RepresentationIdentifier"),
    ),
}


def builtin_provenance(rule_id: str) -> dict:
    declaration = DECLARATIONS.get(rule_id)
    if declaration is None:
        return {}
    kind, reference, inputs = declaration
    return {"source": RuleSource(kind=kind, reference=reference), "required_inputs": inputs}
