from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from axiom.repo import audit_chain, auth, calculations, pages  # noqa: F401 - register tables for metadata comparison
from axiom.repo.db import alembic_config, get_engine, migrate
from axiom.repo.tables import comparisons, metadata, models, projects, revisions


def test_migrations_match_table_definitions(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'm.db'}")
    migrate(engine)
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), metadata) == []


def test_model_sections_migration_round_trips_existing_rows(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'sections.db'}")
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0028")
        conn.execute(projects.insert().values(id=1, name="Project"))
        conn.execute(models.insert().values(id=1, project_id=1, name="Model"))

    for revision in ("0029", "0028", "0029"):
        with engine.begin() as conn:
            config.attributes["connection"] = conn
            if revision == "0029":
                command.upgrade(config, revision)
                required_sections = conn.execute(select(projects.c.required_sections)).scalar_one()
                model = conn.execute(select(models)).one()
                assert required_sections == [] and model.section is None
                conn.execute(projects.update().values(required_sections=["АР"]))
                conn.execute(models.update().values(section="АР"))
            else:
                command.downgrade(config, revision)
                assert "required_sections" not in {c["name"] for c in inspect(conn).get_columns("projects")}
                assert "section" not in {c["name"] for c in inspect(conn).get_columns("models")}
            assert conn.execute(select(projects.c.id, projects.c.name)).one() == (1, "Project")
            assert conn.execute(select(models.c.id, models.c.project_id, models.c.name)).one() == (
                1,
                1,
                "Model",
            )
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []


def test_auth_migration_round_trips_without_removing_projects(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'auth.db'}")
    config = alembic_config(engine)
    auth_tables = {"users", "api_tokens", "project_members", "audit_log"}
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0016")
        conn.execute(projects.insert().values(name="Existing project"))
        before = set(inspect(conn).get_table_names())

    for revision, expected in [
        ("0017", before | auth_tables),
        ("0016", before),
        ("0017", before | auth_tables),
    ]:
        with engine.begin() as conn:
            config.attributes["connection"] = conn
            if revision == "0016":
                command.downgrade(config, revision)
            else:
                command.upgrade(config, revision)
            assert set(inspect(conn).get_table_names()) == expected
            assert conn.execute(select(projects.c.name)).scalar_one() == "Existing project"


def test_revisions_unique_names_preserve_existing_rows(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'm.db'}")
    config = alembic_config(engine)
    revision_data = {
        "model_id": 9,
        "file_size": 123,
        "schema_name": "IFC4",
        "length_scale": 1.0,
        "status": "accepted",
        "metadata_json": {"source": "test"},
        "stage": "design",
    }
    tables = (projects, models, revisions, comparisons)
    # columns from migrations after 0016 do not exist at 0015
    added_later = {
        "concept_manifest_json", "jurisdiction", "object_type", "required_sections", "section",
            "suitability", "revision_code", "building_use",
    }  # fmt: skip
    queries = [
        select(*(c for c in table.c if c.name not in added_later)).order_by(table.c.id) for table in tables
    ]
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0015")
        conn.execute(projects.insert().values(id=7, name="Project"))
        conn.execute(models.insert().values(id=9, project_id=7, name="Model"))
        conn.execute(
            revisions.insert(),
            [
                dict(revision_data, id=101, seq=1, file_sha256="a" * 64),
                dict(revision_data, id=207, seq=2, file_sha256="b" * 64),
            ],
        )
        conn.execute(
            comparisons.insert().values(
                id=30, base_revision_id=101, head_revision_id=207, identity_unstable=False, summary_json={}
            )
        )
        before = [conn.execute(query).all() for query in queries]

    migrate(engine)

    with engine.begin() as conn:
        assert [conn.execute(query).all() for query in queries] == before
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        constraints = inspect(conn).get_unique_constraints("revisions")
        assert {tuple(key["column_names"]): key["name"] for key in constraints} == {
            ("model_id", "file_sha256"): "uq_revisions_model_id_file_sha256",
            ("model_id", "seq"): "uq_revisions_model_id_seq",
        }
        for seq, sha, column in [(3, "a" * 64, "file_sha256"), (1, "c" * 64, "seq")]:
            with pytest.raises(IntegrityError, match=rf"revisions\.model_id, revisions\.{column}"):
                conn.execute(revisions.insert().values(**revision_data, seq=seq, file_sha256=sha))


def test_downgrade_0020_refuses_while_concept_models_exist(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'm.db'}")
    migrate(engine)
    with engine.begin() as conn:
        conn.execute(projects.insert().values(id=1, name="P"))
        conn.execute(models.insert().values(id=1, project_id=1, name="Plain"))
        conn.execute(
            models.insert().values(id=2, project_id=1, name="C", concept_manifest_json={"brief": {}})
        )
    config = alembic_config(engine)
    with engine.begin() as conn, pytest.raises(RuntimeError, match="concept model"):
        config.attributes["connection"] = conn
        command.downgrade(config, "0019")
    with engine.begin() as conn:
        conn.execute(models.delete().where(models.c.id == 2))
        config.attributes["connection"] = conn
        command.downgrade(config, "0019")  # plain models only: allowed


def test_clash_depth_columns_round_trip(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'm.db'}")
    config = alembic_config(engine)
    for revision, present in [("0026", True), ("0025", False), ("0026", True)]:
        with engine.begin() as conn:
            config.attributes["connection"] = conn
            (command.upgrade if present else command.downgrade)(config, revision)
            columns = {c["name"] for c in inspect(conn).get_columns("clash_runs")}
            assert ({"a_classes", "b_classes"} <= columns) is present


def test_job_error_code_round_trips_existing_rows(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'm.db'}")
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0035")
        conn.execute(
            text(
                "INSERT INTO jobs (kind, payload_json, status, progress, error_message)"
                " VALUES ('pipeline', '{}', 'error', 0, 'old failure')"
            )
        )
        command.upgrade(config, "0036")
        assert conn.execute(text("SELECT error_code FROM jobs")).scalar() is None
        command.downgrade(config, "0035")
        assert "error_code" not in {c["name"] for c in inspect(conn).get_columns("jobs")}
        assert conn.execute(text("SELECT error_message FROM jobs")).scalar() == "old failure"


def test_job_error_code_backfill_maps_only_exact_legacy_messages(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'm.db'}")
    config = alembic_config(engine)
    unsupported = '{"conformance": {"status": "unsupported"}}'
    legacy = [
        ("exceeded the time limit of 600 s", None, "timeout"),
        ("the processing worker crashed (the file may be malformed or too large)", None, "worker_crashed"),
        ("exceeded the memory limit", None, "out_of_memory"),
        ("there is not enough disk space to process this file", None, "insufficient_disk_space"),
        ("interrupted: the server restarted while this job was running", None, "interrupted"),
        ("a.ifc is not a readable IFC file: boom", '{"conformance": {"status": "error"}}', "unreadable_ifc"),
        ("a.ifc is not a readable IFC file: boom", unsupported, "unsupported_schema"),
        ("processing failed; see the server log for details", None, None),
        ("something nobody emits", None, None),
    ]
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0036")
        for i, (message, result, _) in enumerate(legacy):
            conn.execute(
                text(
                    "INSERT INTO jobs (id, kind, payload_json, status, progress, error_message, result_json)"
                    " VALUES (:id, 'pipeline', '{}', 'error', 0, :m, :r)"
                ),
                {"id": i + 1, "m": message, "r": result},
            )
        conn.execute(  # already coded rows and non-error rows are left alone
            text(
                "INSERT INTO jobs (id, kind, payload_json, status, progress, error_message, error_code)"
                " VALUES (100, 'pipeline', '{}', 'error', 0, 'exceeded the memory limit', 'internal_error'),"
                " (101, 'pipeline', '{}', 'done', 1, NULL, NULL)"
            )
        )

        def codes() -> dict[int, str | None]:
            return dict(conn.execute(text("SELECT id, error_code FROM jobs")).all())

        command.upgrade(config, "0037")
        expected = {i + 1: code for i, (_, _, code) in enumerate(legacy)} | {100: "internal_error", 101: None}
        assert codes() == expected
        command.downgrade(config, "0036")
        command.upgrade(config, "0037")  # idempotent: a second pass changes nothing
        assert codes() == expected


def test_foreign_keys_have_leading_indexes(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'indexes.db'}")
    migrate(engine)
    inspector = inspect(engine)
    missing = []
    for table in inspector.get_table_names():
        keys = [inspector.get_pk_constraint(table)["constrained_columns"]]
        keys.extend(i["column_names"] for i in inspector.get_indexes(table))
        keys.extend(i["column_names"] for i in inspector.get_unique_constraints(table))
        for fk in inspector.get_foreign_keys(table):
            columns = fk["constrained_columns"]
            if not any(key[: len(columns)] == columns for key in keys):
                missing.append((table, columns))
    assert missing == []


def test_migration_chains_historical_entries_and_detects_edits(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'chain.db'}")
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0038")
        conn.execute(
            text("INSERT INTO audit_log (method, path, status) VALUES (:method, :path, :status)"),
            [
                {"method": "GET", "path": "/first", "status": 200},
                {"method": "POST", "path": "/second", "status": 201},
            ],
        )
    migrate(engine)

    with engine.connect() as conn:
        rows = auth.export_audit_log(conn)
    assert audit_chain.verify_chain(rows)
    assert not audit_chain.verify_chain([{**rows[0], "status": 404}, rows[1]])
    assert not audit_chain.verify_chain(rows[1:])


def test_calculation_contributors_backfill_the_author(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'contributors.db'}")
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0039")
        conn.exec_driver_sql("INSERT INTO users (id, name) VALUES (7, 'u')")
        conn.exec_driver_sql("INSERT INTO projects (id, name, required_sections) VALUES (1, 'p', '[]')")
        for calc_id, author in ((1, 7), (2, None)):
            conn.exec_driver_sql(
                "INSERT INTO calculations (id, project_id, title, discipline, method, clause, clause_source,"
                " status, element_global_ids, results_json, created_by)"
                " VALUES (?, 1, 't', 'other', 'm', '', 'pending_source', 'draft', '[]', '[]', ?)",
                (calc_id, author),
            )

    for revision in ("0040", "0039", "0040"):
        with engine.begin() as conn:
            config.attributes["connection"] = conn
            if revision == "0039":
                command.downgrade(config, revision)
            else:
                command.upgrade(config, revision)
                rows = conn.exec_driver_sql("SELECT contributor_ids FROM calculations ORDER BY id")
                assert [r[0] for r in rows] == ["[7]", "[]"]


def test_gate_default_migration_moves_only_provably_untouched_projects(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'gate.db'}")
    config = alembic_config(engine)

    def step(revision: str, direction=command.upgrade) -> None:
        with engine.begin() as conn:
            config.attributes["connection"] = conn
            direction(config, revision)

    def severities() -> dict[int, str]:
        with engine.connect() as conn:
            assert conn.execute(select(models.c.id)).scalars().all() == [1]  # no cascade from the column swap
            return dict(conn.execute(select(projects.c.id, projects.c.gate_block_severity)).all())

    step("0040")
    with engine.begin() as conn:
        for pid, day, score in ((1, "01", 80), (2, "03", 80), (3, "03", 80), (4, "03", 70)):
            conn.execute(
                text(
                    "INSERT INTO projects (id, name, created_at, gate_min_score) "
                    "VALUES (:id, :name, :at, :score)"
                ),
                {"id": pid, "name": f"p{pid}", "at": f"2026-12-{day} 00:00:00", "score": score},
            )
        conn.execute(models.insert().values(id=1, project_id=2, name="Model"))
        conn.execute(
            text(
                "INSERT INTO audit_log (at, method, path, status) VALUES "
                "('2026-12-02 00:00:00', 'PUT', '/api/v1/projects/3/gate-policy', 200)"
            )
        )

    step("head")
    # 1 predates the log, 3 was set by someone, 4 has a custom floor
    assert severities() == {1: "critical", 2: "high", 3: "critical", 4: "critical"}
    with engine.begin() as conn:
        conn.execute(projects.insert().values(id=5, name="new"))
    assert severities()[5] == "high"

    step("0040", command.downgrade)
    assert severities()[5] == "high"
    step("head")
