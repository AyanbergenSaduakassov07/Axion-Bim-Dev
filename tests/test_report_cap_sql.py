"""Known answers for bounded report details and copilot finding pages."""

from pathlib import Path

import pytest
from sqlalchemy import Engine, event, insert

from axiom.copilot.tools import Scope, run_tool
from axiom.findings import Finding
from axiom.repo.audits import insert_audit_run
from axiom.repo.db import get_engine, migrate
from axiom.repo.tables import revisions
from axiom.report import DETAIL_CAP, cap_detail
from axiom.services import projects, reports


@pytest.fixture
def stored_audit(tmp_path: Path) -> tuple[Scope, int, int]:
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    project = projects.create_project(engine, "Test project")
    model = projects.create_model(engine, project, "Test model")
    outcomes = [("A", "pass"), ("B", "fail"), ("A", "warning"), ("B", "pass"), ("A", "error")]
    outcomes.extend(("A", "fail" if i % 2 else "pass") for i in range(DETAIL_CAP))
    items = tuple(
        Finding(
            identity_key=f"k{i}",
            rule_id=rule,
            rule_version="1",
            status=status,
            severity="high",
            category="metadata",
            dimension="metadata",
            issue_key="test",
            global_id=None,
            step_id=None,
            ifc_class=None,
            element_name=None,
            expected=None,
            actual=None,
            message=f"finding {i}",
            evidence={},
        )
        for i, (rule, status) in enumerate(outcomes)
    )
    with engine.begin() as conn:
        rev = conn.execute(
            insert(revisions).returning(revisions.c.id),
            dict(
                model_id=model,
                seq=1,
                file_sha256="a" * 64,
                file_size=0,
                schema_name="IFC4",
                length_scale=1.0,
                status="extracted",
                metadata_json={},
            ),
        ).scalar_one()
        audit = insert_audit_run(
            conn,
            rev,
            dict(
                ruleset_version="1",
                engine_version="test",
                status="complete",
                summary_json={
                    "reproducibility": {},
                    "counts": {},
                    "rules": [],
                    "mhi": {"score": 90, "coverage": 100},
                },
            ),
            items,
        )
    return Scope(engine, project), rev, audit.id


def _record_sql(engine: Engine) -> list[str]:
    statements: list[str] = []
    event.listen(
        engine, "before_cursor_execute", lambda _conn, _cursor, sql, *_: statements.append(sql.lower())
    )
    return statements


@pytest.mark.parametrize("cap", [0, 1, DETAIL_CAP, DETAIL_CAP + 3])
def test_sql_report_cap_matches_legacy_detail(stored_audit: tuple[Scope, int, int], cap: int) -> None:
    scope, _, audit_id = stored_audit
    full = reports.build(scope.engine, audit_id)
    statements = _record_sql(scope.engine)

    capped = reports.build(scope.engine, audit_id, detail_cap=cap)

    assert capped == cap_detail(full, cap)
    assert any("row_number() over" in sql for sql in statements)
    assert any("count(" in sql and "group by" in sql for sql in statements)


@pytest.mark.parametrize(
    ("status", "offset", "total", "keys", "has_more"),
    [
        (None, 1, DETAIL_CAP // 2 + 2, ["k4", "k6"], True),
        ("pass", 0, DETAIL_CAP // 2 + 1, ["k0", "k5"], True),
        (None, DETAIL_CAP // 2 + 1, DETAIL_CAP // 2 + 2, [f"k{DETAIL_CAP + 4}"], False),
        (None, DETAIL_CAP + 1, DETAIL_CAP // 2 + 2, [], False),
    ],
)
def test_copilot_findings_filters_and_pages_in_sql(
    stored_audit: tuple[Scope, int, int],
    status: str | None,
    offset: int,
    total: int,
    *,
    keys: list[str],
    has_more: bool,
) -> None:
    scope, revision, audit_id = stored_audit
    statements = _record_sql(scope.engine)
    page = run_tool(
        scope,
        "findings",
        {
            "revision_id": revision,
            "status": status,
            "severity": "high",
            "rule_id": "A",
            "limit": 2,
            "offset": offset,
        },
    )

    assert (page["audit_run_id"], page["total"], page["offset"], page["has_more"]) == (
        audit_id,
        total,
        offset,
        has_more,
    )
    assert [item["identity_key"] for item in page["items"]] == keys
    assert all(
        item["status"] != "pass" if status is None else item["status"] == status for item in page["items"]
    )
    queries = [sql for sql in statements if "from findings" in sql]
    assert len(queries) == 2
    assert any("count(" in sql for sql in queries)
    assert any("limit" in sql and "offset" in sql for sql in queries)
