"""W69 audit findings: each test is one way a check said more than it knew."""

import pytest
from sqlalchemy import select, update

from axiom.clash import clash_tree
from axiom.concept import ConceptBriefV1
from axiom.config import Settings
from axiom.repo.db import get_engine, migrate
from axiom.repo.tables import audit_runs
from axiom.repo.tables import jobs as job_rows
from axiom.report.sources import _register
from axiom.rules.engine import AuditOutput
from axiom.services import audits, concepts, jobs, projects
from tests.fixtures.clash_factory import build_corpus
from tests.fixtures.factory import stable_guid
from tests.test_api import V1, _model, _upload
from tests.test_api import client as api_client  # noqa: F401 - a fixture
from tests.test_precheck import _audit, _clash, _finding, _revision, client, delivery  # noqa: F401


def test_an_element_without_a_body_is_reported_as_skipped():
    structure, mep, _ = build_corpus()
    axis = mep.create_entity(
        "IfcShapeRepresentation",
        mep.by_type("IfcGeometricRepresentationContext")[0],
        "Axis",
        "Curve3D",
        [mep.create_entity("IfcPolyline", [mep.createIfcCartesianPoint((0.0, 0.0, 0.0))] * 2)],
    )
    mep.create_entity(
        "IfcWall",
        stable_guid("axis-only"),
        Representation=mep.create_entity("IfcProductDefinitionShape", None, None, [axis]),
    )
    skipped = []
    clash_tree(
        structure, mep, 0.01, on_skip_b=lambda element, reason: skipped.append((element.is_a(), reason))
    )
    assert skipped == [("IfcWall", "no Body representation")]


@pytest.mark.parametrize(
    "filtered",
    [
        {"a_classes": ["IfcWall"]},
        {"b_classes": ["IfcWall"]},
        {"tolerance_m": 0.05},
        {"ignore_rules": [{"a_class": "IfcWall", "b_class": "*"}]},
        {"pair_settings": [{"a_model_id": 1, "b_model_id": 1, "tolerance_m": 0.2}]},
        {"pair_settings": [{"a_model_id": 1, "b_model_id": 1, "tolerance_m": 0.01, "insulation": False}]},
        "other model not run",
    ],
)
def test_a_filtered_clash_run_never_reads_as_no_open_clashes(client, delivery, filtered):  # noqa: F811
    project, model, revision = delivery
    c = client
    other = c.post(f"{V1}/projects/{project}/models", json={"name": "Structure"}).json()["id"]
    with c.app.state.engine.begin() as conn:
        other_revision = _revision(conn, other)
        audit = _audit(conn, revision, model, {})
        both = {"revision_ids": [revision, other_revision], "model_pairs": [[model, other]]}
        if filtered == "other model not run":
            values = {"revision_ids": [revision], "model_pairs": [[model, model]]}
        else:
            values = both | filtered
        _clash(conn, project, model, revision, **values)
    line = c.get(f"{V1}/audits/{audit}/precheck").json()["lines"][3]
    assert line["status"] == "not_checked", line


def test_a_default_clash_run_over_every_model_still_counts(client, delivery):  # noqa: F811
    project, model, revision = delivery
    with client.app.state.engine.begin() as conn:
        audit = _audit(conn, revision, model, {})
        _clash(
            conn,
            project,
            model,
            revision,
            ignore_rules=[{"a_class": "IfcCovering", "b_class": "*"}],
        )
    line = client.get(f"{V1}/audits/{audit}/precheck").json()["lines"][3]
    assert line["status"] == "issues"


def test_the_file_line_does_not_claim_a_georeferencing_check(client, delivery):  # noqa: F811
    _, model, revision = delivery
    with client.app.state.engine.begin() as conn:
        audit = _audit(conn, revision, model, {"IFC-SCHEMA": {"pass": 1}, "GEO-002": {"pass": 1}})
    for lang, wanted in (("en", "GlobalId uniqueness"), ("ru", "GlobalId"), ("kk", "GlobalId")):
        url = f"{V1}/audits/{audit}/precheck?lang={lang}"
        evidence = client.get(url).json()["lines"][0]["evidence"]
        assert wanted in evidence
        assert not any(word in evidence for word in ("georeferencing", "геопривязки", "геобайланыс"))


def _outcome(rule: str, status: str) -> AuditOutput:
    from axiom.findings import identity_key  # noqa: PLC0415
    from axiom.ids.adapter import RuleMeta, RuleSource, Scope  # noqa: PLC0415

    meta = RuleMeta(
        id=rule,
        version="1",
        name=rule,
        category="information",
        severity="high",
        dimension="information",
        scope=Scope.MODEL,
        applies_to=(),
        description="",
        source=RuleSource(kind="ids", reference=rule, edition="1.0"),
    )
    finding = _finding(1, rule, status).model_copy(
        update={"identity_key": identity_key(1, rule, None, "0/0")}
    )
    return AuditOutput((finding,), {rule: {status: 1}}, "1", (meta,))


def test_a_pack_spec_never_overwrites_the_customer_spec_with_the_same_identifier():
    merged = audits._merge(_outcome("IDS:FIRE", "fail"), _outcome("IDS:FIRE", "pass"))
    assert merged.counts == {"IDS:FIRE": {"fail": 1}, "IDS:FIRE#2": {"pass": 1}}
    assert [m.id for m in merged.rules] == ["IDS:FIRE", "IDS:FIRE#2"]
    assert [f.rule_id for f in merged.findings] == ["IDS:FIRE", "IDS:FIRE#2"]
    assert len({f.identity_key for f in merged.findings}) == 2


def test_certificate_carries_the_open_kz_norm_failures(api_client, ifc_path):  # noqa: F811
    mid = _model(api_client)
    pid = api_client.get(f"{V1}/models/{mid}").json()["project_id"]
    api_client.put(
        f"{V1}/projects/{pid}/gate-policy",
        json={"min_score": 0, "block_severity": "critical", "require_ids": False},
    )
    aid = _upload(api_client, mid, ifc_path("clean"))["result"]["audit_run_id"]
    document = next(d for d in _register()["documents"] if any(r.get("implemented") for r in d["clauses"]))
    rule = next(r["implemented"] for r in document["clauses"] if r.get("implemented"))
    with api_client.app.state.engine.begin() as conn:
        summary = conn.execute(select(audit_runs.c.summary_json).where(audit_runs.c.id == aid)).scalar_one()
        summary["counts"][rule] = {"fail": 2}
        summary["rules"].append({"id": rule, "source": {"reference": document["designation"]}})
        conn.execute(update(audit_runs).where(audit_runs.c.id == aid).values(summary_json=summary))

    response = api_client.post(f"{V1}/audits/{aid}/certificates", json={"issued_by": "x"})
    assert response.status_code == 201, response.text
    coverage = response.json()["payload"]["coverage"]
    live = api_client.get(f"{V1}/audits/{aid}/gate").json()["coverage"]
    assert [(r["designation"], r["failed"]) for r in coverage] == [
        (r["designation"], r["failed"]) for r in live
    ]
    assert sum(row["failed"] for row in coverage) == 2


def test_concept_models_respect_the_per_user_job_cap(tmp_path, monkeypatch):
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'c.db'}", max_user_jobs=1)
    engine = get_engine(settings.db_url)
    migrate(engine)
    project = projects.create_project(engine, "P")
    project = getattr(project, "id", project)

    def brief(name: str) -> ConceptBriefV1:
        return ConceptBriefV1(
            name=name, length_m=8, width_m=6, wall_height_m=3, wall_thickness_m=0.2, slab_thickness_m=0.15
        )

    first = concepts.create(engine, settings, project, brief("a"), 7)
    monkeypatch.setattr(concepts.uploads, "_commit", lambda *_: pytest.fail("published a rejected IFC"))
    with pytest.raises(jobs.JobLimitError):
        concepts.create(engine, settings, project, brief("b"), 7)
    assert concepts.create(engine, settings, project, brief("a"), 7) == first  # a replay is free
    with engine.connect() as conn:
        assert conn.execute(select(job_rows.c.user_id)).scalars().all() == [7]
    assert len(list(settings.files_dir.glob("*.ifc"))) == 1  # the rejected file is not kept


def test_missing_geometry_counts_only_physical_leaves():
    structure, mep, _ = build_corpus()
    wall = mep.create_entity("IfcWall", stable_guid("empty"))
    assembly = mep.create_entity("IfcElementAssembly", stable_guid("parent"))
    mep.create_entity(
        "IfcRelAggregates", stable_guid("parts"), RelatingObject=assembly, RelatedObjects=[wall]
    )
    mep.create_entity("IfcVirtualElement", stable_guid("virtual"))
    skipped = []
    clash_tree(structure, mep, 0.01, on_skip_b=lambda element, reason: skipped.append(element))
    assert skipped == [wall]


def test_partner_revision_must_be_current(client, delivery):  # noqa: F811
    project, model, revision = delivery
    other = client.post(f"{V1}/projects/{project}/models", json={"name": "Structure"}).json()["id"]
    with client.app.state.engine.begin() as conn:
        audit = _audit(conn, revision, model, {})
        _clash(
            conn,
            project,
            model,
            revision,
            revision_ids=[revision, _revision(conn, other)],
            model_pairs=[[model, other]],
        )
    url = f"{V1}/audits/{audit}/precheck"
    assert client.get(url).json()["lines"][3]["status"] == "issues"
    with client.app.state.engine.begin() as conn:
        _revision(conn, other, seq=2)
    assert client.get(url).json()["lines"][3]["status"] == "not_checked"


@pytest.mark.parametrize("unique", [{}, {"GEO-002": {"not_evaluated": 1}}])
def test_file_requires_unique_ids_check(client, delivery, unique):  # noqa: F811
    _, model, revision = delivery
    with client.app.state.engine.begin() as conn:
        audit = _audit(conn, revision, model, {"IFC-SCHEMA": {"pass": 1}, "bSI-IFC001": {"pass": 1}} | unique)
    line = client.get(f"{V1}/audits/{audit}/precheck").json()["lines"][0]
    assert line["status"] == "not_checked"
    assert line["evidence"].endswith("Checks did not complete for GlobalId uniqueness.")
