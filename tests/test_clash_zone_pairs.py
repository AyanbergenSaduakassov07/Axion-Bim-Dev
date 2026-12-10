from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from axiom.api import create_app
from axiom.config import Settings
from axiom.services import clash, projects
from tests.fixtures.clash_factory import _model
from tests.test_clash_matrix import _run
from tests.test_clash_zones import _add_elements, _add_zone, _ingest


def _zone_models(engine: Engine, settings: Settings) -> tuple[int, int, int, int]:
    project = projects.create_project(engine, "Tower")
    first, second, source = (projects.create_model(engine, project, name) for name in ("A", "B", "Zones"))
    for model_id, populate in ((first, _add_elements), (second, _add_elements), (source, _add_zone)):
        model, body = _model()
        populate(model, body)
        _ingest(engine, model_id, model, settings)
    return project, first, second, source


@pytest.mark.parametrize("isolate", [False, True])
def test_zone_pair_globs_round_trip_and_allow_partial_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolate: bool
) -> None:
    monkeypatch.setenv("AXIOM_CLASH_ISOLATE_MB", "0" if isolate else "700")
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'zones.db'}")
    app = create_app(settings, run_jobs=False)
    engine = app.state.engine
    with TestClient(app) as client:
        project, first, second, source = _zone_models(engine, settings)
        options = [
            {"a_model_id": source, "b_model_id": first, "tolerance_m": 0.6, "zone_names": ["Plant"]},
            {"a_model_id": source, "b_model_id": second, "tolerance_m": 0.01, "zone_names": ["Absent*"]},
        ]
        payload = {
            "mode": "zones",
            "model_pairs": [[source, first], [source, second]],
            "zone_names": ["Boiler*"],
        }
        run, hits = _run(client, engine, settings, project, {**payload, "pair_settings": options})
        assert run["model_pairs"] == [[source, first]]
        assert f"({source}, {second}) not evaluated" in run["reason"]
        assert "['Absent*']" in run["reason"]
        assert {hit["b_model"] for hit in hits} == {"A"}
        assert len(hits) == 2
        stored = clash.get_run(engine, run["id"])["pair_settings"]
        defaults = {"clearance_m": None, "responsible": None, "insulation": None}
        assert stored == [{**defaults, **option} for option in options]
        assert [setting["zone_names"] for setting in run["pair_settings"]] == [["Plant"], ["Absent*"]]

        run, hits = _run(
            client,
            engine,
            settings,
            project,
            {
                **payload,
                "zone_names": ["Maintenance*"],
                "pair_settings": [options[0]],
            },
        )
        assert run["model_pairs"] == [[source, first], [source, second]]
        assert run["reason"] is None
        assert {hit["b_model"] for hit in hits} == {"A", "B"}
        assert len(hits) == 4


def test_zone_pair_validation_in_service_and_api(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'zones.db'}")
    app = create_app(settings, run_jobs=False)
    engine = app.state.engine
    with TestClient(app) as client:
        project, first, _, source = _zone_models(engine, settings)
        pairs = [(source, first)]
        pair = {"a_model_id": source, "b_model_id": first, "tolerance_m": 0.01}
        cases = [
            ("zones", {"a_model_id": first, "b_model_id": source}, 422, "directed"),
            ("zones", {"clearance_m": 0.05}, 422, "clearance_m"),
            ("zones", {"insulation": True}, 422, "insulation"),
            ("zones", {"zone_names": []}, 400, "zone_names"),
            ("zones", {"zone_names": ["Plant", " "]}, 400, "blank"),
            ("hard", {"zone_names": ["Plant"]}, 422, "zone_names"),
            ("clearance", {"zone_names": ["Plant"]}, 422, "zone_names"),
            ("openings", {}, 422, "pair_settings"),
        ]
        for mode, fields, status, message in cases:
            setting = {**pair, **fields}
            with pytest.raises(ValueError, match=message):
                clash.run(
                    engine,
                    project,
                    settings.files_dir,
                    mode=mode,
                    model_pairs=pairs,
                    pair_settings=[setting],
                    clearance_m=0.05,
                )
            response = client.post(
                f"/api/v1/projects/{project}/clash-runs",
                json={
                    "mode": mode,
                    "model_pairs": pairs,
                    "pair_settings": [setting],
                    "clearance_m": 0.05,
                },
            )
            assert response.status_code == status, response.text
            assert message in response.json()["error"]["message"]
