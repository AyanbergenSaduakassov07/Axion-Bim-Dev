"""Print implementation counts for the public READMEs as JSON."""

import json
from pathlib import Path

import yaml

from axiom.rules import builtin_rules
from axiom.rules.bsi import BSI_RULES
from axiom.rules.bsi_alignment import BSI_ALIGNMENT_RULES
from axiom.rules.bsi_georef import BSI_GEOREF_RULES
from axiom.rules.bsi_psets import BSI_PSET_RULES
from axiom.rules.bsi_representation import BSI_REPRESENTATION_RULES
from axiom.rules.bsi_semantics import BSI_SEMANTICS_RULES
from axiom.rules.kz_fire import FIRE_RULES
from axiom.rules.kz_mgn import MGN_RULES
from axiom.rules.kz_norms import NORM_RULES

ROOT = Path(__file__).resolve().parents[1]


def coverage_stats() -> dict[str, int]:
    register = ROOT / "standards/kz/norm-register.yaml"
    documents = yaml.safe_load(register.read_text(encoding="utf-8"))["documents"]
    checkable = [
        clause
        for document in documents
        for clause in document["clauses"]
        if clause["checkable"] in {"ifc_geometry", "ifc_property"}
    ]
    bsi_rule_groups = (
        BSI_RULES,
        BSI_ALIGNMENT_RULES,
        BSI_GEOREF_RULES,
        BSI_PSET_RULES,
        BSI_REPRESENTATION_RULES,
        BSI_SEMANTICS_RULES,
    )
    implemented = [clause for clause in checkable if clause.get("implemented")]
    return {
        "norm_documents": len(documents),
        "checkable_clauses": len(checkable),
        # The register records implementation by rule ID. Implemented clauses whose
        # checkable is needs_input are excluded on purpose: only machine-checkable ones count.
        "implemented_clauses": len(implemented),
        # basis: see docs/standards/norm-register.md ("Clause basis").
        "derived_clauses": sum(clause.get("basis") == "derived" for clause in implemented),
        "declared_clauses": sum(clause.get("basis") == "declared" for clause in implemented),
        # +1: QTO-002 (plausibility) runs with geometry but is not in builtin_rules().
        "axiom_rules": len(builtin_rules()) + 1,
        "bsi_rules": sum(map(len, bsi_rule_groups)),
        "kz_norm_rules": len(NORM_RULES),
        "kz_fire_rules": len(FIRE_RULES),
        "kz_mgn_rules": len(MGN_RULES),
    }


if __name__ == "__main__":
    print(json.dumps(coverage_stats(), indent=2))
