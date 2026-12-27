"""Project standards selection and pack evaluation. Draft packs stay labelled."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from pathlib import Path

import ifcopenshell
import yaml
from sqlalchemy import Engine

from axiom.findings import Category, CheckStatus, Severity
from axiom.ids import run_ids
from axiom.repo import browse as browse_repo
from axiom.repo import projects as repo
from axiom.rules.bsi import _finding
from axiom.rules.engine import REPORTED, AuditOutput, CheckResult, RuleMeta, Scope
from axiom.rules.property_consistency import load_rules, run_property_consistency
from axiom.rules.provenance import RuleSource
from axiom.standards import Pack, list_packs, resolve
from axiom.standards.loin import pack_loin
from axiom.standards.naming import check_container_id, check_status_codes, load_profile
from axiom.standards.resolver import RESOLVABLE

NAMING_RULE_ID = "ISO19650-NAME-001"
STATUS_RULE_ID = "ISO19650-STATUS-001"
_STATUS = {
    "pass": CheckStatus.PASS,
    "fail": CheckStatus.WARNING,
    "warning": CheckStatus.WARNING,
    "insufficient_data": CheckStatus.INSUFFICIENT_DATA,
}


def _pack_out(p: Pack) -> dict:
    return {
        "id": p.id,
        "version": p.version,
        "jurisdiction": p.jurisdiction,
        "object_types": list(p.object_types),
        "stages": list(p.stages),
        "status": p.status,
        "draft": p.draft,
        "loin": p.loin is not None,
        "sha256": p.hash,
    }


def catalog() -> list[dict]:
    """Every pack that can be resolved: what the picker offers."""
    return [_pack_out(p) for p in list_packs() if p.status in RESOLVABLE]


def loin(pack_id: str) -> dict:
    """ISO 7817-1 LOIN of a resolvable pack; LookupError when the pack is unknown or declares none."""
    pack = next((p for p in list_packs() if p.id == pack_id and p.status in RESOLVABLE), None)
    result = pack_loin(pack) if pack else None
    if result is None:
        raise LookupError(f"no LOIN for pack {pack_id!r}")
    return result


def get_selection(engine: Engine, project_id: int) -> dict:
    with engine.connect() as conn:
        project = browse_repo.get_project(conn, project_id)
        if project is None:
            raise LookupError(f"project {project_id} not found")
    return {
        "jurisdiction": project.jurisdiction,
        "object_type": project.object_type,
        "building_use": project.building_use,
        "packs": [_pack_out(p) for p in resolve(project.jurisdiction, project.object_type)],
    }


def set_selection(
    engine: Engine,
    project_id: int,
    jurisdiction: str | None,
    object_type: str | None,
    *,
    building_use_update: dict[str, str | None] | None = None,
    update_packs: bool = True,
) -> dict:
    if (jurisdiction is None) != (object_type is None):
        raise ValueError("jurisdiction and object_type are set together or cleared together")
    if jurisdiction is not None and not resolve(jurisdiction, object_type):
        raise ValueError(f"no pack for jurisdiction {jurisdiction!r} and object type {object_type!r}")
    values = {"jurisdiction": jurisdiction, "object_type": object_type} if update_packs else {}
    if building_use_update is not None:
        values["building_use"] = building_use_update["building_use"]
    with engine.begin() as conn:
        if browse_repo.get_project(conn, project_id) is None:
            raise LookupError(f"project {project_id} not found")
        repo.set_standards(conn, project_id, values)
    return get_selection(engine, project_id)


def building_use_for_revision(engine: Engine, revision_id: int) -> str | None:
    with engine.connect() as conn:
        return repo.building_use_for_revision(conn, revision_id)


def packs_for_revision(engine: Engine, revision_id: int, stage: str | None) -> list[Pack]:
    """Packs the revision's project selected, filtered by the audit stage."""
    with engine.connect() as conn:
        project_id, _ = repo.project_and_stage_for_revision(conn, revision_id)
        jurisdiction, object_type = repo.standards_selection(conn, project_id)
    return resolve(jurisdiction, object_type, stage)


def _specs(pack: Pack) -> dict[str, dict]:
    """Specification identifier -> its sources.yaml entry (clause, requirement status, source)."""
    return yaml.safe_load((pack.dir / "sources.yaml").read_text(encoding="utf-8")).get("specifications") or {}


def spec_obligation(pack: Pack, spec: dict) -> int | None:
    """D-61: normative weight 3 only for a requirement verified against its clause in a verified pack;
    a draft mapping keeps the IDS default (None -> 2)."""
    return 3 if pack.status == "verified" and spec.get("requirement") == "verified" else None


def run_packs(packs: list[Pack], ifc_path: Path, model_id: int) -> list[AuditOutput]:
    """One IDS run per pack file; each rule's source names the pack, its status and the spec's clause."""
    outs = []
    for pack in packs:
        specs = _specs(pack)
        for ids_path in pack.ids_files:
            out = run_ids(ifc_path, ids_path, model_id)
            rules = tuple(
                replace(
                    m,
                    source=replace(
                        m.source,
                        reference=f"{pack.ref} [{pack.status}] {m.source.reference}",
                        clause=specs.get(m.source.reference, {}).get("clause"),
                        obligation=spec_obligation(pack, specs.get(m.source.reference, {})),
                    ),
                )
                for m in out.rules
            )
            outs.append(replace(out, rules=rules))
    return outs


def run_property_consistency_packs(packs: list[Pack], ifc_path: Path, model_id: int) -> list[AuditOutput]:
    configs = [(p, load_rules(p.property_consistency)) for p in packs if p.property_consistency is not None]
    if not configs:
        return []
    model = ifcopenshell.open(str(ifc_path)) if ifc_path.is_file() else None
    return [run_property_consistency(model, model_id, p.id, p.ref, rules) for p, rules in configs]


def _naming_meta(pack: Pack, profile: dict) -> RuleMeta:
    return RuleMeta(
        id=NAMING_RULE_ID,
        version=str(profile["version"]),
        name="ISO 19650 information container ID",
        category=Category.METADATA,
        severity=Severity.MEDIUM,  # a naming slip is reported, never rejects a delivery
        dimension=Category.METADATA,
        scope=Scope.MODEL,
        applies_to=(),
        description="The model name follows the project's ISO 19650-2 container ID convention.",
        source=RuleSource(
            kind="ids",  # a requirement pack the project opted into, like a customer IDS
            reference=f"{pack.ref} [{pack.status}] ISO 19650-2 §5.1.7; {profile['source']}",
            edition=str(profile["version"]),
            clause="5.1.7",
        ),
        required_inputs=("model name",),
    )


def run_naming(packs: list[Pack], model_name: str, model_id: int) -> AuditOutput | None:
    """ISO 19650 container ID check of the model name; None when no resolved pack carries a naming profile."""
    pack = next((p for p in packs if p.naming), None)
    if pack is None:
        return None
    profile = load_profile(pack.naming)
    meta = _naming_meta(pack, profile)
    tally: Counter = Counter()
    findings = []
    for r in check_container_id(model_name, profile):
        res = CheckResult(
            _STATUS[r.status],
            f"name:{r.field}",
            expected=r.table,
            actual=r.value,
            message=f"{r.field}: {r.message}",
            evidence={"model_name": model_name},
        )
        tally[res.status.value] += 1
        if res.status in REPORTED:
            findings.append(_finding(model_id, meta, None, res))
    return AuditOutput(
        tuple(findings), {NAMING_RULE_ID: dict(tally)}, f"naming@{profile['version']}", (meta,)
    )


def run_status(
    packs: list[Pack], suitability: str | None, revision_code: str | None, model_id: int
) -> AuditOutput | None:
    """Check a revision's suitability and revision codes against the resolved naming profile."""
    pack = next((p for p in packs if p.naming), None)
    if pack is None:
        return None
    profile = load_profile(pack.naming)
    if not (profile.get("suitability") and profile.get("revision")):
        return None
    meta = replace(
        _naming_meta(pack, profile),
        id=STATUS_RULE_ID,
        name="ISO 19650 suitability and revision codes",
        description="The model revision codes follow the project's ISO 19650-2 naming profile.",
        source=RuleSource(
            kind="ids",
            reference=f"{pack.ref} [{pack.status}] ISO 19650-2 §5.1.7; UK NA status and revision",
            edition=str(profile["version"]),
            clause="5.1.7 / NA status and revision",
        ),
        required_inputs=("suitability code", "revision code"),
    )
    checked = check_status_codes(suitability, revision_code, profile)
    result = CheckResult(
        _STATUS[checked.status],
        f"status:{checked.field}",
        expected=checked.table,
        actual=checked.value,
        message=checked.message,
        evidence={"suitability": suitability, "revision_code": revision_code},
    )
    findings = (_finding(model_id, meta, None, result),) if result.status in REPORTED else ()
    return AuditOutput(findings, {meta.id: {result.status.value: 1}}, f"status@{meta.version}", (meta,))
