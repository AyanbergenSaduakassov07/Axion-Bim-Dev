"""Advisory review of model declarations and Axiom's measured indicators."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict

from ifcopenshell import file

from axiom.findings import Category, CheckStatus, Severity
from axiom.passport import Passport
from axiom.rules.bsi import _finding
from axiom.rules.engine import AuditOutput, CheckResult, RuleMeta, Scope
from axiom.rules.provenance import RuleSource
from axiom.tep import TepItem

PASS_PREFIX, TEP_PREFIX = "AX-PASS-", "AX-TEP-"
REVIEW_PREFIXES = (PASS_PREFIX, TEP_PREFIX)

_PASSPORT_CHECKS = {
    "project": "IfcProject.Name",
    "project-phase": "IfcProject.Phase",
    "project-description": "IfcProject.Description",
    "creation-time": "Project owner history creation time",
    "units": "Length, area and volume project units",
    "authoring": "Authoring application and organisation",
    "site-address": "IfcSite.SiteAddress",
    "land-title": "IfcSite.LandTitleNumber",
    "georeference": "Site coordinates or a map conversion",
    "building": "IfcBuilding.Name",
}


def _passport_results(passport: Passport) -> Iterable[tuple[str, int | None, CheckResult]]:
    pairs = (
        ("project", passport.projects, lambda p: p["attributes"]["Name"]),
        ("project-phase", passport.projects, lambda p: p["attributes"]["Phase"]),
        ("project-description", passport.projects, lambda p: p["attributes"]["Description"]),
        ("land-title", passport.sites, lambda site: site["attributes"]["LandTitleNumber"]),
        ("creation-time", (), lambda _: None),
        (
            "site-address",
            passport.sites,
            lambda s: any(any(a["attributes"].values()) for a in s["addresses"]),
        ),
        ("building", passport.buildings, lambda b: b["attributes"]["Name"]),
        ("units", (), lambda _: None),
        ("authoring", (), lambda _: None),
        ("georeference", (), lambda _: None),
    )
    model_values = {
        "creation-time": passport.creation_time is not None,
        "units": len(passport.units) == 3,
        "authoring": any(a["attributes"]["ApplicationFullName"] for a in passport.applications)
        and any(o["attributes"]["Name"] for o in passport.organisations),
        "georeference": bool(
            any(c["attributes"]["TargetCRS"] is not None for c in passport.map_conversions)
            or "eastings" in passport.legacy_georeference
            or any(s["attributes"]["RefLatitude"] and s["attributes"]["RefLongitude"] for s in passport.sites)
        ),
    }
    for key, entities, has_value in pairs:
        for entity in entities or (None,):
            present = bool(has_value(entity)) if entity is not None else model_values.get(key, False)
            yield (
                key,
                entity["step_id"] if entity is not None else None,
                CheckResult(
                    CheckStatus.PASS if present else CheckStatus.WARNING,
                    key,
                    _PASSPORT_CHECKS[key],
                    None if present else "No declaration",
                    "Axiom passport advisory. Model declaration is missing." if not present else "",
                ),
            )


def _tep_result(item: TepItem) -> CheckResult:
    if item.key == "net_area_excess":
        return CheckResult(
            CheckStatus.WARNING,
            item.key,
            "Net floor area at or below the Axiom geometric gross floor area",
            f"{item.measured:g} {item.unit} excess",
            "Axiom geometric advisory. Measured net floor area exceeds measured gross floor area.",
            evidence=asdict(item),
        )
    if item.status == "differ" or not item.declared:
        actual = f"{item.measured:g} {item.unit}" if item.measured is not None else "No geometry measurement"
        expected = ", ".join(f"{v.source}: {v.value:g} {item.unit}" for v in item.declared)
        return CheckResult(
            CheckStatus.WARNING,
            item.key,
            expected or f"An IFC declaration for {item.label}",
            actual if item.declared else "No declaration",
            "Axiom geometric advisory. The IFC declaration differs from the measurement."
            if item.declared
            else "Axiom geometric advisory. The IFC declaration is missing.",
            evidence={**asdict(item), "declared": [asdict(value) for value in item.declared]},
        )
    return CheckResult(CheckStatus.PASS if item.status == "agree" else CheckStatus.NOT_EVALUATED, item.key)


def _meta(rule_id: str, label: str, method: str) -> RuleMeta:
    return RuleMeta(
        id=rule_id,
        version="1",
        name=label,
        category=Category.INFORMATION,
        severity=Severity.LOW,
        dimension="model_consistency",
        scope=Scope.MODEL,
        applies_to=(),
        description=method,
        source=RuleSource(kind="heuristic", reference=method),
        required_inputs=("Stored IFC",),
    )


def run_passport_review(model: file, passport: Passport, tep: list[TepItem], model_id: int) -> AuditOutput:
    metas = {}
    counts = {}
    findings = []

    def record(meta: RuleMeta, step: int | None, result: CheckResult) -> None:
        metas.setdefault(meta.id, meta)
        counts.setdefault(meta.id, Counter())[result.status.value] += 1
        if result.status == CheckStatus.WARNING:
            entity = model.by_id(step) if step is not None else None
            anchor = f"#{step}" if entity is not None and not entity.GlobalId else None
            findings.append(_finding(model_id, meta, entity, result, anchor=anchor))

    for key, step, result in _passport_results(passport):
        meta = _meta(PASS_PREFIX + key.upper(), _PASSPORT_CHECKS[key], "Axiom model passport advisory")
        record(meta, step, result)
    for item in tep:
        meta = _meta(TEP_PREFIX + item.key.upper().replace("_", "-"), item.label, item.method)
        record(meta, item.step_id, _tep_result(item))
    return AuditOutput(
        tuple(findings), {k: dict(v) for k, v in counts.items()}, "passport@1", tuple(metas.values())
    )
