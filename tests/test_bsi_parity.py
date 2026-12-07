"""Parity with the buildingSMART validation rules on their own labelled test files (S2 gate).

Opt-in: set AXIOM_BSI_RULES_DIR to a checkout of buildingSMART/ifc-gherkin-rules at PINNED_SHA.
A `fail-` file must yield a failure or warning; `pass-` and `na-` files must yield neither.
"""

from __future__ import annotations

import os
from pathlib import Path

import ifcopenshell
import pytest

from axiom.rules.bsi import BSI_RULES, PINNED_SHA, run_bsi
from axiom.rules.bsi_alignment import BSI_ALIGNMENT_RULES
from axiom.rules.bsi_georef import BSI_GEOREF_RULES
from axiom.rules.bsi_psets import BSI_PSET_RULES
from axiom.rules.bsi_representation import BSI_REPRESENTATION_RULES
from axiom.rules.bsi_semantics import BSI_SEMANTICS_RULES

ROOT = os.environ.get("AXIOM_BSI_RULES_DIR")
pytestmark = pytest.mark.skipif(not ROOT, reason="AXIOM_BSI_RULES_DIR not set")
# Wave 5 tasks add their ruleset here (one line each).
ALL_RULES = (
    *BSI_RULES,
    *BSI_ALIGNMENT_RULES,
    *BSI_GEOREF_RULES,
    *BSI_SEMANTICS_RULES,
    *BSI_PSET_RULES,
    *BSI_REPRESENTATION_RULES,
)
ALIGNMENT_IDS = {m.id for m, _ in BSI_ALIGNMENT_RULES}


def _cases() -> list[tuple[str, Path]]:
    if not ROOT:
        return []
    files = Path(ROOT) / "test" / "files"
    cases = []
    for meta, _ in ALL_RULES:
        rid = meta.id.removeprefix("bSI-")
        for f in sorted((files / rid[:3] / rid.lower()).glob("*.ifc")):
            if f.name.split("-")[0] in {"pass", "fail", "na"}:
                cases.append((meta.id, f))
    return cases


@pytest.mark.parametrize(("rule_id", "path"), _cases(), ids=lambda v: getattr(v, "name", v))
def test_outcome_matches_the_bsi_label(rule_id: str, path: Path) -> None:
    if rule_id == "bSI-IFC101":
        statuses = set(run_bsi(path, 1).counts[rule_id])
    else:
        model = ifcopenshell.open(str(path))
        if rule_id in ALIGNMENT_IDS and model.schema != "IFC4X3":
            pytest.skip("alignment rules run on IFC4X3 only (run_bsi)")
        fn = dict((m.id, f) for m, f in ALL_RULES)[rule_id]
        statuses = {r.status.value for _, r in fn(model)}
    assert "error" not in statuses, f"rule errored where bSI gives a verdict: {path.name}"
    failed = bool(statuses & {"fail", "warning"})
    assert failed is path.name.startswith("fail-"), f"{statuses} at bSI {PINNED_SHA[:7]}"


def test_the_checkout_is_at_the_pinned_sha() -> None:
    assert ROOT
    head = (Path(ROOT) / ".git" / "HEAD").read_text().strip()  # detached checkout stores the sha
    assert head == PINNED_SHA


@pytest.mark.parametrize("meta", [m for m, _ in ALL_RULES], ids=lambda m: m.id)
def test_severity_follows_the_feature_tag(meta) -> None:
    assert ROOT
    feature = (Path(ROOT) / "features" / "rules" / meta.source.uri.split("features/rules/")[1]).read_text()
    industry = "@industry-practice" in feature
    assert (meta.severity == "medium") is industry, f"{meta.id}: tag says industry-practice={industry}"


@pytest.mark.parametrize(("rule_id", "path"), _cases(), ids=lambda v: getattr(v, "name", v))
def test_identity_keys_are_unique(rule_id: str, path: Path) -> None:
    keys = [f.identity_key for f in run_bsi(path, 1).findings if f.rule_id == rule_id]
    assert len(keys) == len(set(keys))
