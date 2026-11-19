from dataclasses import replace

import pytest
from pydantic import ValidationError

from axiom.query import QueryError, QueryRefused, ReadQuery, execute
from axiom.repo.db import get_engine, migrate
from axiom.services import projects, revisions
from axiom.vocab import FieldPath, get_pack
from tests.fixtures.factory import stable_guid

REF = "synthetic-structural@1.0.0"


@pytest.fixture
def run_query(tmp_path, ifc_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'query.db'}")
    migrate(engine)
    project_id = projects.create_project(engine, "Demo")
    model_id = projects.create_model(engine, project_id, "Structure")

    def run(fixture: str = "clean", **changes):
        rid = revisions.ingest(engine, model_id, ifc_path(fixture), files_dir=tmp_path / "files").revision_id
        pack = changes.pop("resolved_pack", get_pack(REF))
        scope = changes.pop("project_id", project_id)
        body = {"pack": pack.ref, "revision_id": rid, "term": "column"} | changes
        return execute(engine, scope, pack, ReadQuery.model_validate(body))

    return run


def test_known_answers_paginate_and_use_si_values(run_query):
    query = {
        "select": ["name", "material", "classification", "column_length"],
        "where": [{"field": "column_length", "op": "ge", "value": 3}],
        "limit": 1,
        "offset": 1,
    }
    out = run_query("weird_units", **query)
    gid, name = sorted((stable_guid(f"C{i}"), f"C{i}") for i in range(1, 5))[1]
    assert out.total == 4 and out.has_more is True
    assert out.items[0].model_dump() == {
        "global_id": gid,
        "name": name,
        "values": {
            "name": name,
            "material": ["C30/37"],
            "classification": ["Ss_20_10_75_35"],
            "column_length": 3.0,
        },
    }
    assert out.evidence.pack_ref == REF and out.evidence.pack_digest == get_pack(REF).digest
    assert out.evidence.paths["column_length"].qto == "Qto_ColumnBaseQuantities"
    assert out.evidence.authoritative
    assert out.model_dump_json() == run_query("weird_units", **query).model_dump_json()


def test_filters_read_revision_values_and_do_not_select_them(run_query):
    missing = run_query("rev3", term="wall", where=[{"field": "fire_rating", "op": "missing"}])
    assert [(item.name, item.values) for item in missing.items] == [("W1", {})]
    changed = run_query(
        "rev2", term="wall", where=[{"field": "fire_rating", "op": "contains", "value": "90"}]
    )
    assert [item.name for item in changed.items] == ["W5"]
    internal = run_query(term="wall", where=[{"field": "is_external", "op": "eq", "value": False}])
    assert {item.name for item in internal.items} == {"W5", "W6"}


def test_duplicate_guids_keep_all_elements_in_step_order(run_query):
    out = run_query("duplicate_guid", term="wall", select=["name"])
    assert out.total == 6
    assert [e.global_id for e in out.items] == sorted(e.global_id for e in out.items)
    assert [e.name for e in out.items if e.global_id == stable_guid("W1")] == ["W1", "W2"]


def test_classification_path_scopes_to_the_declared_system(run_query):
    pack = get_pack(REF)
    field = replace(
        pack.field("classification"), path=FieldPath(kind="classification", system="Other system")
    )
    pack = replace(pack, fields=tuple(field if f.id == field.id else f for f in pack.fields))
    out = run_query(resolved_pack=pack, select=["classification"], limit=1)
    assert out.items[0].values == {"classification": None}


@pytest.mark.parametrize(
    ("parts", "message"),
    [
        ({"select": ["Pset_ColumnCommon.LoadBearing"]}, "not in pack"),
        ({"where": [{"field": "fire_rating", "op": "present"}]}, "does not apply"),
        ({"aggregate": {"fn": "sum", "field": "material"}}, "number"),
        ({"term": "does_not_exist"}, "not in pack"),
    ],
)
def test_invalid_queries_are_rejected(run_query, parts, message):
    with pytest.raises(QueryError, match=message):
        run_query(**parts)


def test_query_rejects_extra_keys_and_missing_comparison_operands():
    base = {"pack": REF, "revision_id": 1, "term": "wall"}
    with pytest.raises(ValidationError):
        ReadQuery.model_validate(base | {"unexpected": True})
    with pytest.raises(ValidationError):
        ReadQuery.model_validate(base | {"where": [{"field": "name", "op": "eq"}]})
    with pytest.raises(ValidationError):
        ReadQuery.model_validate(base | {"where": [{"field": "name", "op": "present", "extra": 1}]})


def test_unverified_terms_and_fields_require_opt_in(run_query):
    pack = get_pack(REF)
    pack = replace(
        pack, terms=tuple(replace(t, verified=False) if t.id == "column" else t for t in pack.terms)
    )
    with pytest.raises(QueryRefused) as err:
        run_query(resolved_pack=pack, select=["column_load_bearing"])
    assert set(err.value.unverified) == {"column", "column_load_bearing"}
    out = run_query(resolved_pack=pack, select=["column_load_bearing"], allow_unverified=True)
    assert not out.evidence.authoritative
    assert set(out.evidence.unverified) == {"column", "column_load_bearing"}
    assert all(item.values == {"column_load_bearing": True} for item in out.items)


@pytest.mark.parametrize(("fn", "expected"), [("sum", 1.08), ("count", 4), ("min", 0.27), ("max", 0.27)])
def test_aggregate_uses_all_matching_rows_before_pagination(run_query, fn, expected):
    out = run_query(aggregate={"fn": fn, "field": "column_volume"}, limit=1)
    assert out.total == 4 and out.aggregate == pytest.approx(expected)


def test_count_field_excludes_missing_values(run_query):
    out = run_query("rev3", term="wall", aggregate={"fn": "count", "field": "fire_rating"})
    assert out.total == 5 and out.aggregate == 4


def test_revision_must_belong_to_project(run_query):
    with pytest.raises(LookupError, match="not found"):
        run_query(project_id=999)
