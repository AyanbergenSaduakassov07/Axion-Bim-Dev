from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axiom import delivery_plan
from axiom.api import create_app
from axiom.config import Settings
from axiom.repo.tables import revisions
from axiom.services import auth, projects

HEADER = "container,suitability,due_stage\n"


def test_delivery_plan_known_answers() -> None:
    rows = delivery_plan.parse_plan(
        "\ufeff" + HEADER + " Structure ,S2,design\nMEP,S2,\nSite,A1,\nLegacy,S1,\n"
        "Absent,S1,\nDraft,,\nRepeat,S1,\n repeat ,S2,\nAmbiguous,S1,\n"
    )
    assert rows[0].due_stage == "design"
    assert rows[1].due_stage is None
    delivered = [
        ("STRUCTURE", "A2", "C02", "construction"),
        (" mep ", "S1", "P01", "design"),
        ("Site", "S0", "P01", "design"),
        ("Legacy", None, "P01", "design"),
        ("Draft", None, None, None),
        ("Repeat", "S1", "P01", "design"),
        ("Ambiguous", "S1", "P01", "design"),
        (" AMBIGUOUS ", "S2", "P02", "design"),
        ("Extra", "S0", "P01", "design"),
    ]
    result = delivery_plan.PlanResult
    assert delivery_plan.check_plan(rows, delivered) == [
        result("Structure", "delivered", "pass", "S2", "A2"),
        result("MEP", "delivered", "pass", "S2", "S1"),
        result("Site", "suitability_unmet", "fail", "A1", "S0"),
        result("Legacy", "no_suitability", "not_evaluated", "S1", None),
        result("Absent", "missing", "fail", "S1", None),
        result("Draft", "delivered", "pass", None, None),
        result("Repeat", "duplicate", "fail", "S1", "S1"),
        result("repeat", "duplicate", "fail", "S2", "S1"),
        result("Ambiguous", "duplicate", "fail", "S1", None),
        result("Extra", "unplanned", "fail", None, "S0"),
    ]


def test_profile_without_state_order_uses_exact_match() -> None:
    rows = delivery_plan.parse_plan(HEADER + "First,S1,\nSecond,S1,\n")
    delivered = [("First", "S1", None, None), ("Second", "S2", None, None)]
    assert [row.issue for row in delivery_plan.check_plan(rows, delivered, profile={})] == [
        "delivered",
        "suitability_unmet",
    ]


def test_bep_order_ranks_codes_within_a_state_and_falls_back_outside_it() -> None:
    rows = delivery_plan.parse_plan(HEADER + "Low,S4,\nHigh,S2,\nCase,S3,\nOutside,S2,\n")
    delivered = [("Low", "S2", None, None), ("High", "S4", None, None), ("Case", "S3", None, None),
                 ("Outside", "S1", None, None)]  # fmt: skip
    order = ("s1", "S2", "S3", "S4")  # BEP codes match case-insensitively
    assert [r.issue for r in delivery_plan.check_plan(rows, delivered)] == ["delivered"] * 4  # state only
    assert [r.issue for r in delivery_plan.check_plan(rows, delivered, suitability_order=order)] == [
        "suitability_unmet",
        "delivered",
        "delivered",
        "suitability_unmet",
    ]
    # A1 is outside the BEP order, so the CDE state decides: published meets shared
    a1 = delivery_plan.check_plan(rows[:1], [("Low", "A1", None, None)], suitability_order=order)
    assert a1[0].issue == "delivered"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "line 1.*header"),
        ("container,stage,suitability\n", "line 1.*header"),
        (HEADER + "Structure,S1\n", "line 2.*expected 3 fields"),
        (HEADER + "Structure,S1,\n,,\n", "line 3.*container is empty"),
        (HEADER + '"Structure,S1,\n', "line 2.*unexpected end of data"),
    ],
)
def test_parse_plan_rejects_invalid_csv(text: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        delivery_plan.parse_plan(text)


def test_api_checks_only_latest_revisions_in_project(tmp_path: Path) -> None:
    app = create_app(Settings(tmp_path, f"sqlite:///{tmp_path / 'plan.db'}", auth=True), run_jobs=False)
    with TestClient(app) as client:
        engine = app.state.engine
        project = projects.create_project(engine, "Tower")
        viewer = auth.create_user(engine, "viewer")
        auth.set_member(engine, project, viewer, "viewer")
        client.headers["Authorization"] = f"Bearer {auth.issue_token(engine, viewer, max_days=90)}"
        structure = projects.create_model(engine, project, "Structure")
        projects.create_model(engine, project, "Draft")
        projects.ensure_model(engine, "Another project", "Absent")
        with engine.begin() as conn:
            conn.execute(
                revisions.insert(),
                [
                    dict(model_id=structure, seq=seq, file_sha256=str(seq) * 64,
                         file_size=128, schema_name="IFC4", length_scale=1.0, status="extracted",
                         metadata_json={}, stage="design", suitability=code, revision_code="P01")
                    for seq, code in [(2, "S0"), (1, "A1")]
                ],
            )  # fmt: skip

        path = f"/api/v1/projects/{project}/delivery-plan-check"
        response = client.post(path, json={"plan_csv": HEADER + "Structure,S2,\nDraft,S1,\nAbsent,,\n"})
        assert response.status_code == 200, response.text
        assert response.json() == [
            dict(container="Structure", issue="suitability_unmet", status="fail", expected="S2", actual="S0"),
            dict(container="Draft", issue="missing", status="fail", expected="S1", actual=None),
            dict(container="Absent", issue="missing", status="fail", expected=None, actual=None),
        ]
        bep = client.post(
            path, json={"plan_csv": HEADER + "Structure,S0,\n", "suitability_order": ["S1", "S0"]}
        )
        assert bep.json()[0]["issue"] == "delivered"
        repeated = client.post(path, json={"plan_csv": HEADER, "suitability_order": ["S1", " s1 "]})
        assert repeated.status_code == 422
        invalid = client.post(path, json={"plan_csv": HEADER + ",S2,\n"})
        assert invalid.status_code == 422
        assert "line 2" in invalid.json()["error"]["message"]
