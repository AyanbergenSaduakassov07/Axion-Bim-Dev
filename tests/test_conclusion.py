"""Known answers for the expert-conclusion pre-check (Order 225)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert

from axiom import conclusion
from axiom.api import create_app
from axiom.conclusion import DISCLAIMER, NOT_IN_MODEL, build_conclusion, render_html, render_markdown
from axiom.config import Settings
from axiom.findings import Finding, identity_key
from axiom.repo import audits as audit_repo
from axiom.repo.tables import revisions

V1 = "/api/v1"
QUOTE = "Эвакуационные выходы должны быть четко обозначены."
# one violated clause per section; КЖ/КР has no register rows yet, so the fixture supplies its own
FIXTURE = {
    "АР": ("KZ-NORM-A", "ДОК-А 1.1"),
    "КЖ/КР": ("KZ-NORM-B", "ДОК-Б 2.1"),
    "ОВ": ("KZ-NORM-C", "ДОК-В 3.1"),
    "ВК": ("KZ-NORM-D", "ДОК-Г 4.1"),
    "ЭО": ("KZ-NORM-E", "ДОК-Д 5.1"),
    "ПБ": ("KZ-NORM-F", "ДОК-Е 6.1"),
    "ГП": ("KZ-NORM-G", "ДОК-Ж 7.1"),
}
TAG = {"КЖ/КР": "КЖ", "ЭО": "ЭЛ"}


@pytest.fixture(autouse=True)
def fake_register(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = {
        key: {
            "id": key,
            "section": TAG.get(code, code),
            "quote": f"{key} {QUOTE}",
            "edition": "2024",
            "doc_status": "unverified",
        }
        for code, (_, key) in FIXTURE.items()
    }
    monkeypatch.setattr(conclusion, "register", lambda: rows)


def _finding(rule: str, key: str, status: str = "fail", gid: str = "G1", **extra: object) -> Finding:
    document, clause = key.rsplit(" ", 1)
    return Finding(
        identity_key=identity_key(1, rule, gid, "x"),
        rule_id=rule,
        rule_version="1",
        status=status,
        severity="medium",
        category="geometry",
        dimension="geometry",
        issue_key="x",
        global_id=gid,
        step_id=None,
        ifc_class="IfcDoor",
        element_name=None,
        expected="≥ 0.9 м",
        actual="0.8 м",
        message="m",
        evidence={"register_row_id": key, "document": document, "edition": "2024", "clause": clause, **extra},
    )


def _summary(findings: list[Finding], passes: bool = True) -> dict:
    return {
        "counts": {f.rule_id: {f.status: 1, **({"pass": 1} if passes else {})} for f in findings},
        "rules": [
            {"id": f.rule_id, "source": {"reference": f.evidence["document"], "clause": f.evidence["clause"]}}
            for f in findings
        ],
    }


def _build(findings: list[Finding], **over: object):
    args = {
        "passport": None,
        "tep": [],
        "findings": findings,
        "summary": _summary(findings),
        "required_sections": [],
        "model_tags": set(),
        "checks": [],
    } | over
    return build_conclusion(1, **args)


def test_one_violation_per_section_has_the_item_10_shape() -> None:
    findings = [_finding(rule, key, gid=f"GID-{code}") for code, (rule, key) in FIXTURE.items()]
    result = _build(findings)
    assert [s.code for s in result.sections] == list(FIXTURE)
    for block in result.sections:
        (remark,) = block.remarks
        document, clause = FIXTURE[block.code][1].rsplit(" ", 1)
        assert (remark.document, remark.edition, remark.clause) == (document, "2024", clause)
        assert remark.quote == f"{FIXTURE[block.code][1]} {QUOTE}"
        assert remark.global_ids == [f"GID-{block.code}"]
        assert (remark.measured, remark.required) == ("0.8 м", "≥ 0.9 м")
        assert remark.fix.startswith("Привести к требованию")
        assert block.verdict == "remarks"
    assert result.summary.verdict == "remarks_to_fix"
    assert result.summary.remark_count == 7


def test_insufficient_data_is_needs_input_never_a_remark() -> None:
    result = _build([_finding(*FIXTURE["АР"], status="insufficient_data")])
    block = result.sections[0]
    assert not block.remarks
    assert block.needs_input[0].kind == "needs_input"
    assert block.needs_input[0].fix.startswith("Указать в модели")
    assert result.summary.verdict == "cannot_assess"


def test_elements_of_one_rule_group_into_one_remark() -> None:
    rule, key = FIXTURE["АР"]
    result = _build([_finding(rule, key, gid="B"), _finding(rule, key, gid="A")])
    (remark,) = result.sections[0].remarks
    assert remark.global_ids == ["A", "B"]
    assert remark.element_count == 2


def test_clause_missing_from_register_has_no_quote() -> None:
    finding = _finding("KZ-FIRE-001", "СП РК 2.02-101-2022 5.2.2")
    (remark,) = _build([finding]).sections[5].remarks  # KZ-FIRE-* is ПБ
    assert remark.quote is None
    assert "отсутствует в реестре" in render_markdown(_build([finding]))


def test_missing_passport_fields_are_not_in_model() -> None:
    fields = {f.key: f for f in _build([]).basic_data}
    assert {f.status for f in fields.values()} == {NOT_IN_MODEL}
    assert "customer: " not in render_markdown(_build([]))  # rendered with the Russian label
    assert f"Заказчик: {NOT_IN_MODEL}" in render_markdown(_build([]))


def test_passport_fields_are_taken_from_declarations() -> None:
    passport = {
        "projects": [{"attributes": {"Name": "Клиника"}}],
        "organisations": [
            {"attributes": {"Name": "ТОО Заказчик"}, "roles": [{"attributes": {"Role": "CLIENT"}}]}
        ],
        "actors": [],
        "documents": [],
        "approvals": [],
        "buildings": [
            {
                "attributes": {},
                "property_sets": [
                    {"members": [{"attributes": {"Name": "ResponsibilityLevel", "NominalValue": "II"}}]}
                ],
            }
        ],
        "sites": [],
    }
    result = _build([], passport=passport)
    fields = {f.key: f for f in result.basic_data}
    assert fields["customer"].values == ["ТОО Заказчик"]
    assert fields["designer"].status == NOT_IN_MODEL
    assert result.summary.responsibility_level.value == "II"
    assert result.summary.szz.status == "needs_input"


@pytest.mark.parametrize(
    ("findings", "tep_status", "expected"),
    [
        ([], "agree", "cannot_assess"),
        ([_finding(*FIXTURE["АР"])], "agree", "remarks_to_fix"),
        ([], "differ", "remarks_to_fix"),
    ],
)
def test_verdict(findings: list[Finding], tep_status: str, expected: str) -> None:
    tep = [
        {
            "key": "gross_area",
            "label": "Общая площадь",
            "measured": 10.0,
            "unit": "m2",
            "declared": [{"value": 10.0, "source": "Qto"}],
            "status": tep_status,
            "method": "СП РК 3.02-107-2014 Прил. Б",
            "ifc_class": "IfcBuilding",
            "global_id": "B",
        }
    ]
    assert _build(findings, tep=tep).summary.verdict == expected


def test_all_sections_evaluated_and_clean_is_no_blocking_remarks() -> None:
    findings = [_finding(rule, key, status="pass") for rule, key in FIXTURE.values()]
    result = _build(findings)
    assert [s.verdict for s in result.sections] == ["conforms"] * 7
    assert result.summary.verdict == "no_blocking_remarks"


def test_required_section_missing_from_models_cannot_be_assessed() -> None:
    findings = [_finding(rule, key, status="pass") for rule, key in FIXTURE.values()]
    result = _build(findings, required_sections=["АР"], model_tags={"КЖ"})
    assert (result.sections[0].itz, result.sections[0].verdict) == ("missing", "cannot_assess")
    assert result.sections[1].itz == "not_required"


def test_disclaimer_header_and_footer_without_qr_or_signature() -> None:
    result = _build([])
    assert result.disclaimer == DISCLAIMER
    for text in (render_markdown(result), render_html(result)):
        assert text.count(DISCLAIMER) == 2
        assert "QR" not in text
    assert result.sections[0].expert_name == result.sections[0].expert_certificate == ""


def test_html_escapes_model_text() -> None:
    finding = _finding(*FIXTURE["АР"]).model_copy(update={"message": "<script>x</script>"})
    assert "<script>" not in render_html(_build([finding]))


def test_api_returns_json_and_exports(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'c.db'}")
    with TestClient(create_app(settings, run_jobs=False)) as client:
        project = client.post(f"{V1}/projects", json={"name": "P"}).json()["id"]
        model = client.post(f"{V1}/projects/{project}/models", json={"name": "A", "section": "АР"}).json()[
            "id"
        ]
        rule, key = FIXTURE["АР"]
        with client.app.state.engine.begin() as conn:
            rev = conn.execute(
                insert(revisions).values(
                    model_id=model, seq=1, file_sha256="1" * 64, file_size=1, schema_name="IFC4",
                    length_scale=1, status="ready", metadata_json={},
                )
            ).inserted_primary_key[0]  # fmt: skip
            findings = (_finding(rule, key),)
            audit = audit_repo.insert_audit_run(
                conn,
                rev,
                {
                    "ruleset_version": "1",
                    "engine_version": "1",
                    "status": "completed",
                    "summary_json": {
                        **_summary(list(findings)),
                        "mhi": {},
                        "completeness": {},
                        "reproducibility": {},
                    },
                },
                findings,
            ).id
        body = client.get(f"{V1}/audits/{audit}/conclusion").json()
        assert set(body) == {"disclaimer", "audit_id", "basic_data", "sections", "summary"}
        assert body["sections"][0]["remarks"][0]["global_ids"] == ["G1"]
        export = client.get(f"{V1}/audits/{audit}/conclusion/export?format=md")
        assert export.headers["content-disposition"].startswith("attachment;")
        assert DISCLAIMER in export.text
        assert client.get(f"{V1}/audits/999/conclusion").status_code == 404
