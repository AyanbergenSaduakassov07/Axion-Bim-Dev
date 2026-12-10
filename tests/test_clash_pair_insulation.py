"""G-30: hard-clash insulation can be switched off for one model pair."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from axiom.api import create_app
from axiom.config import Settings
from axiom.services import clash, projects, revisions
from tests.fixtures.clash_factory import _model
from tests.fixtures.factory import stable_guid
from tests.test_clash_depth import _box, _insulated
from tests.test_clash_matrix import _run


def _insulated_project(settings: Settings, engine: Engine) -> tuple[int, int, int, int]:
    insulated = _insulated(0.03, 0.05)
    first, first_body = _model()
    other, other_body = _model()
    _box(first, first_body, ("IfcBeam", "first-gap"), 1.0, origin=(0, 0, 0), depth=1)
    _box(first, first_body, ("IfcBeam", "overlap"), 1.0, origin=(0.13, 0, 0), depth=1)
    _box(other, other_body, ("IfcBeam", "other-gap"), 1.0, origin=(0, 0, 0), depth=1)
    project = projects.create_project(engine, "Tower")
    a, b, c = (projects.create_model(engine, project, name) for name in ("Duct", "First", "Other"))
    for model_id, model in ((a, insulated), (b, first), (c, other)):
        path = settings.data_dir / f"{model_id}.ifc"
        model.write(str(path))
        revisions.ingest(engine, model_id, path, files_dir=settings.files_dir)
    return project, a, b, c


@pytest.mark.parametrize("isolate_mb", ["700", "0"], ids=["shared", "isolated"])
def test_insulation_switch_is_per_pair_and_round_trips(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolate_mb: str
) -> None:
    monkeypatch.setenv("AXIOM_CLASH_ISOLATE_MB", isolate_mb)
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'insulation.db'}")
    app = create_app(settings, run_jobs=False)
    engine = app.state.engine
    with TestClient(app) as client:
        project, a, b, c = _insulated_project(settings, engine)
        payload = {"model_pairs": [[a, b], [a, c]], "a_classes": ["IfcDuctSegment"]}
        pair = {"a_model_id": b, "b_model_id": a, "tolerance_m": 0.01}
        _, baseline = _run(client, engine, settings, project, {**payload, "pair_settings": [pair]})
        expected = {stable_guid(f"depth-{name}") for name in ("first-gap", "other-gap", "overlap")}
        assert {hit["b_global_id"] for hit in baseline} == expected
        assert all(hit["insulation"] == "applied" for hit in baseline)

        setting = {**pair, "insulation": False}
        run, hits = _run(client, engine, settings, project, {**payload, "pair_settings": [setting]})
        assert len(hits) == 2
        assert {hit["b_global_id"]: (hit["insulation"], hit["inflated_by_m"]) for hit in hits} == {
            stable_guid("depth-overlap"): ("off", 0.0),
            stable_guid("depth-other-gap"): ("applied", 0.05),
        }
        assert run["pair_settings"][0]["insulation"] is False


def test_clearance_rejects_an_insulation_opt_out(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'insulation.db'}")
    app = create_app(settings, run_jobs=False)
    engine = app.state.engine
    with TestClient(app) as client:
        project = projects.create_project(engine, "Tower")
        a, b = (projects.create_model(engine, project, name) for name in ("Duct", "Beam"))
        pair: clash.PairSetting = {"a_model_id": a, "b_model_id": b, "tolerance_m": 0.01, "insulation": False}
        with pytest.raises(ValueError, match="insulation.*hard"):
            clash.validate_pair_settings(engine, project, [pair], mode="clearance")

        response = client.post(
            f"/api/v1/projects/{project}/clash-runs",
            json={"mode": "clearance", "clearance_m": 0.05, "pair_settings": [pair]},
        )
        assert response.status_code == 422
        assert "insulation is only supported in hard mode" in response.json()["error"]["message"]
