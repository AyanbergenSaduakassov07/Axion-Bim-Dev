"""Known answers for the four advisory pre-submission checks."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, insert, update

from axiom import i18n
from axiom.api import create_app
from axiom.config import Settings
from axiom.findings import Finding, identity_key
from axiom.repo import audits as audit_repo
from axiom.repo import clash as clash_repo
from axiom.repo import issues
from axiom.repo.tables import projects, revisions
from axiom.services import precheck
from axiom.services.clash import issue_key

V1 = "/api/v1"
KEYS = ["file", "itz", "documentation", "clashes"]
RULES = ["GEO-002", "IFC-SCHEMA", "bSI-IFC001", "IDS:ITZ-01", "AX-PASS-001", "AX-TEP-001"]


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'precheck.db'}")
    with TestClient(create_app(settings, run_jobs=False)) as c:
        yield c


def _revision(conn: Connection, model: int, seq: int = 1) -> int:
    return conn.execute(
        insert(revisions).values(
            model_id=model,
            seq=seq,
            file_sha256=str(seq) * 64,
            file_size=1,
            schema_name="IFC4",
            length_scale=1,
            status="ready",
            metadata_json={},
        )
    ).inserted_primary_key[0]


def _finding(model: int, rule: str, status: str) -> Finding:
    return Finding(
        identity_key=identity_key(model, rule, None, "example"),
        rule_id=rule,
        rule_version="1",
        status=status,
        severity="critical",
        category="identity",
        dimension="identity",
        issue_key="example",
        global_id=None,
        step_id=None,
        ifc_class=None,
        element_name=None,
        expected=None,
        actual=None,
        message="Example finding",
        evidence={},
    )


def _audit(
    conn: Connection,
    revision: int,
    model: int,
    counts: dict[str, dict[str, int]],
    *,
    conformance: dict[str, str] | None = None,
) -> int:
    findings = tuple(
        _finding(model, rule, status)
        for rule, outcomes in counts.items()
        for status in outcomes
        if status in {"fail", "warning", "error", "insufficient_data", "not_evaluated"}
    )
    summary = {
        "counts": counts,
        "conformance": conformance,
        "rules": [],
        "mhi": {"score": 100, "coverage": 100, "dimensions": {}},
        "completeness": {"unresolved_rule_ids": [], "reasons": [], "complete": True},
        "reproducibility": {},
    }
    return audit_repo.insert_audit_run(
        conn,
        revision,
        {"ruleset_version": "1", "engine_version": "1", "status": "completed", "summary_json": summary},
        findings,
    ).id


def _clash(conn: Connection, project: int, model: int, revision: int, **values: object) -> int:
    return clash_repo.insert_run(
        conn,
        {
            "project_id": project,
            "revision_ids": [revision],
            "model_pairs": [[model, model]],
            "status": "done",
            "mode": "hard",
            "engine": "fixture",
            "duration_s": 1,
            "tolerance_m": 0.01,
            **values,
        },
        [
            {
                "clash_key": "hit",
                "a_revision_id": revision,
                "b_revision_id": revision,
                "a_global_id": "A",
                "b_global_id": "B",
                "a_ifc_class": "IfcWall",
                "b_ifc_class": "IfcWall",
                "depth_m": 0.02,
                "x": 0,
                "y": 0,
                "z": 0,
            }
        ]
        if values.get("status", "done") == "done"
        else [],
    )


@pytest.fixture
def delivery(client: TestClient) -> tuple[int, int, int]:
    project = client.post(f"{V1}/projects", json={"name": "Delivery"}).json()["id"]
    model = client.post(
        f"{V1}/projects/{project}/models", json={"name": "Architecture", "section": "АР"}
    ).json()["id"]
    with client.app.state.engine.begin() as conn:
        revision = _revision(conn, model)
    return project, model, revision


@pytest.mark.parametrize("status", ["ok", "issues", "not_checked"])
def test_all_statuses_and_gate_independence(
    client: TestClient, delivery: tuple[int, int, int], status: str
) -> None:
    project, model, revision = delivery
    outcome = {"ok": "pass", "issues": "fail", "not_checked": "not_evaluated"}[status]
    with client.app.state.engine.begin() as conn:
        audit = _audit(conn, revision, model, {r: {outcome: 1} for r in RULES} | {"KZ-NORM-001": {"fail": 1}})
        if status != "not_checked":
            conn.execute(
                update(projects)
                .where(projects.c.id == project)
                .values(required_sections=["АР", "КЖ"] if status == "issues" else ["АР"])
            )
            _clash(conn, project, model, revision)
        if status == "ok":
            issues.upsert(conn, model, [issue_key("hit")], {"state": "closed"})

    url = f"{V1}/audits/{audit}"
    gate = client.get(f"{url}/gate").json()
    response = client.get(f"{url}/precheck")
    assert response.status_code == 200, response.text
    lines = response.json()["lines"]
    assert [line["key"] for line in lines] == KEYS
    assert [line["status"] for line in lines] == [status] * 4
    assert all(line["clauses"] and line["evidence"] and line["href"].startswith("/") for line in lines)
    assert lines[0]["counts"]["blocking"] == (3 if status == "issues" else 0)
    assert "Not compared with drawings" in lines[2]["evidence"]
    assert lines[3]["counts"]["open_hard"] == (1 if status == "issues" else 0)
    if status == "not_checked":
        assert lines[0]["evidence"].endswith(
            "Checks did not complete for the IFC schema, bSI rules, GlobalId uniqueness."
        )
        assert lines[1]["evidence"].endswith(
            "Checks did not complete for required section coverage, IDS conformance."
        )
        assert lines[2]["evidence"].endswith("Checks did not complete for the passport, ТЭП.")
        assert lines[3]["evidence"].endswith("Clash resolution was not assessed.")
    assert client.get(f"{url}/gate").json() == gate


def test_file_evidence_names_unevaluated_schema(client: TestClient, delivery: tuple[int, int, int]) -> None:
    _, model, revision = delivery
    with client.app.state.engine.begin() as conn:
        audit = _audit(
            conn,
            revision,
            model,
            {"IFC-SCHEMA": {"not_evaluated": 1}, "bSI-IFC001": {"pass": 1}, "GEO-002": {"pass": 1}},
        )
    line = client.get(f"{V1}/audits/{audit}/precheck").json()["lines"][0]
    assert line["status"] == "not_checked"
    assert "IFC schema check did not run." in line["evidence"]
    for lang, sentence in (("ru", "Проверка схемы IFC не выполнена."), ("kk", "IFC схемасы тексерілмеді.")):
        localized_line = client.get(f"{V1}/audits/{audit}/precheck?lang={lang}").json()["lines"][0]
        assert localized_line["evidence"].endswith(sentence)


def test_file_evidence_names_incomplete_ifc_validation(
    client: TestClient, delivery: tuple[int, int, int]
) -> None:
    _, model, revision = delivery
    with client.app.state.engine.begin() as conn:
        audit = _audit(
            conn,
            revision,
            model,
            {"IFC-SCHEMA": {"error": 1}, "bSI-IFC001": {"pass": 1}, "GEO-002": {"pass": 1}},
            conformance={"status": "error"},
        )
    line = client.get(f"{V1}/audits/{audit}/precheck").json()["lines"][0]
    assert line["status"] == "not_checked"
    assert line["evidence"].endswith("Checks did not complete for IFC schema validation.")


def test_requires_both_section_content_and_documentation_sources(
    client: TestClient, delivery: tuple[int, int, int]
) -> None:
    project, model, revision = delivery
    with client.app.state.engine.begin() as conn:
        conn.execute(update(projects).where(projects.c.id == project).values(required_sections=["АР"]))
        audit = _audit(
            conn, revision, model, {"AX-PASS-001": {"pass": 1}, "IDS:irrelevant": {"not_applicable": 1}}
        )
    lines = client.get(f"{V1}/audits/{audit}/precheck").json()["lines"]
    assert all(row["status"] == "not_checked" for row in lines)


def test_uses_latest_hard_run_for_revision_and_current_issue_state(
    client: TestClient, delivery: tuple[int, int, int]
) -> None:
    project, model, revision = delivery
    with client.app.state.engine.begin() as conn:
        audit = _audit(conn, revision, model, {})
        _clash(conn, project, model, revision, status="error")
        run = _clash(conn, project, model, revision)
        _clash(conn, project, model, revision, mode="clearance")
        _clash(conn, project, model, _revision(conn, model, seq=2))
        issues.upsert(conn, model, [issue_key("hit")], {"state": "accepted"})
    url = f"{V1}/audits/{audit}/precheck"
    line = client.get(url).json()["lines"][3]
    assert line["status"] == "issues"
    assert line["run_date"]
    assert f"clashRun={run}" in line["href"]
    with client.app.state.engine.begin() as conn:
        _clash(conn, project, model, revision, status="not_evaluated")
    line = client.get(url).json()["lines"][3]
    assert line["status"] == "not_checked"
    assert line["evidence"].endswith("Checks did not complete for hard clashes.")


def test_report_and_api_localize_the_precheck(client: TestClient, delivery: tuple[int, int, int]) -> None:
    _, model, revision = delivery
    with client.app.state.engine.begin() as conn:
        audit = _audit(conn, revision, model, {})
    url = f"{V1}/audits/{audit}"
    assert "чертежами" in client.get(f"{url}/precheck?lang=ru").json()["lines"][2]["evidence"]
    report = client.post(f"{url}/reports?format=html&lang=ru")
    assert report.status_code == 200, report.text
    assert report.text.index("Предварительная проверка для Госэкспертизы") < report.text.index(
        "Полнота проверки"
    )
    assert "Не завершены проверки (схема IFC, правила bSI, уникальность GlobalId)." in report.text
    assert all(f'id="precheck-line-{key}"' in report.text for key in KEYS)
    assert client.get(f"{V1}/audits/999/precheck").status_code == 404


def test_clash_line_label_is_a_positive_statement_with_translations() -> None:
    label = precheck._LABELS["clashes"]
    assert label == "No open hard clashes"
    assert label in i18n.RU and label in i18n.KK
