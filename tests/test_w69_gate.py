"""W69 review follow-ups: legacy unit-less rows, IDS gate wiring, twin anchors, length unit type."""

import ifcopenshell
import ifcopenshell.api.pset
import ifcopenshell.guid
from sqlalchemy import select, update

from axiom.extract import extract
from axiom.extract.extractor import has_length_unit
from axiom.ids import run_ids
from axiom.repo import audits as audit_repo
from axiom.repo import browse, revisions, tables
from axiom.repo.db import get_engine, migrate
from axiom.repo.projects import insert_model, insert_project
from axiom.services import gate, precheck
from tests.test_precheck import _revision, client, delivery  # noqa: F401 - fixtures
from tests.test_w69_engine import CUSTOMER_RULE, PACK_RULE, _description_ids, _model


def test_legacy_unit_less_rows_never_read_as_metres(tmp_path):
    snap = extract(_model(tmp_path / "m.ifc", walls=1))
    url = f"sqlite:///{tmp_path / 'r.db'}"
    engine = get_engine(url)
    migrate(engine)
    with engine.begin() as conn:
        model = insert_model(conn, insert_project(conn, "p"), "m")
        rev = revisions.insert_snapshot(conn, model, snap).id
        # a row ingested before the unit check: metres stored, no LENGTHUNIT in the metadata
        meta = snap.meta.model_dump(mode="json") | {"units": {}}
        conn.execute(update(tables.revisions).where(tables.revisions.c.id == rev).values(metadata_json=meta))
        conn.execute(update(tables.spatial_nodes).values(elevation_m=3000.0))
        loaded = revisions.load_snapshot(conn, rev)
        assert {e.origin_m for e in loaded.elements} == {None}
        assert {n.elevation_m for n in loaded.spatial} == {None}
        assert {n.elevation_m for n in browse.spatial_tree(conn, rev)[0]} == {None}
        conn.execute(update(tables.spatial_nodes).values(ifc_class="IfcBuildingStorey"))
        assert {n.elevation_m for n in browse.storeys(conn, rev)} == {None}
        assert {o for o, _ in browse.element_locators(conn, rev).values()} <= {None}
        # a revision with a declared unit keeps its values
        conn.execute(
            update(tables.revisions)
            .where(tables.revisions.c.id == rev)
            .values(metadata_json=snap.meta.model_dump(mode="json"))
        )
        assert {n.elevation_m for n in browse.storeys(conn, rev)} == {3000.0}
        assert [o for o, _ in browse.element_locators(conn, rev).values()] == [(0.0, 0.0, 0.0)]
        assert conn.execute(select(tables.elements.c.origin_x)).scalars().all() == [0.0]


def test_customer_ids_on_the_wrong_schema_plus_a_passing_pack_stays_undecided(client, delivery):  # noqa: F811
    _, model, revision = delivery
    summary = {
        "counts": {"IDS:p": {"pass": 1}, "IDS:c": {"not_applicable": 1}},
        "rules": [PACK_RULE, CUSTOMER_RULE],
        "ids_version_mismatch": "IDS targets IFC4; model is IFC2X3",
        "mhi": {"score": 100, "coverage": 100, "dimensions": {}},
        "completeness": {"unresolved_rule_ids": [], "reasons": [], "complete": True},
        "reproducibility": {"packs": [{"id": "p"}]},
    }
    with client.app.state.engine.begin() as conn:
        audit = audit_repo.insert_audit_run(
            conn,
            _revision(conn, model, 7),
            {"ruleset_version": "1", "engine_version": "1", "status": "completed", "summary_json": summary,
             "ids_hash": "a" * 64},
            (),
        )  # fmt: skip
        assert gate.for_audit(conn, audit)["decision"] == "undecided"
        itz = next(x for x in precheck.gosexpertiza_precheck(conn, audit.id).lines if x.key == "itz")
        assert "IDS conformance" in itz._incomplete


def _walls(path, ratings: list[str | None]):
    f = ifcopenshell.file(schema="IFC4")
    f.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new())
    for rating in ratings:
        wall = f.create_entity("IfcWall")
        if rating:
            pset = ifcopenshell.api.pset.add_pset(f, product=wall, name="Pset_WallCommon")
            ifcopenshell.api.pset.edit_pset(f, pset=pset, properties={"FireRating": rating})
    f.write(str(path))
    return path


def _keys(tmp_path, ratings) -> list[str]:
    out = run_ids(_walls(tmp_path / "t.ifc", ratings), _description_ids(tmp_path / "d.ids"), 1)
    return [f.identity_key for f in out.findings if f.status == "fail"]


def test_entities_without_global_id_are_told_apart_by_their_property_sets(tmp_path):
    a, b = _keys(tmp_path, ["REI30", "REI60"])
    assert _keys(tmp_path, ["REI60", "REI30"]) == [b, a]


def test_a_new_identical_twin_never_inherits_an_old_key(tmp_path):
    assert not set(_keys(tmp_path, [None, None])) & set(_keys(tmp_path, [None, None, None]))


def test_a_context_dependent_unit_is_not_a_length_unit(tmp_path):
    f = ifcopenshell.open(str(_model(tmp_path / "c.ifc", units=False)))
    unit = f.create_entity("IfcContextDependentUnit", UnitType="LENGTHUNIT", Name="module")
    f.by_type("IfcProject")[0].UnitsInContext = f.create_entity("IfcUnitAssignment", Units=[unit])
    assert not has_length_unit(f)
