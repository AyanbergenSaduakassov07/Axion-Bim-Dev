"""The Alembic chain on a real PostgreSQL server.

Set AXIOM_TEST_PG_URL (postgresql+psycopg://...) to run. Each test creates its own uniquely named database
and leaves it behind, so point the URL at a throwaway server.
"""

import os
import uuid

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from axiom.repo import audit_chain, auth, calculations, pages  # noqa: F401 - register tables for comparison
from axiom.repo.db import alembic_config, get_engine
from axiom.repo.tables import metadata

PG_URL = os.environ.get("AXIOM_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="AXIOM_TEST_PG_URL is not set")


@pytest.fixture
def pg_engine():
    name = f"axiom_test_{uuid.uuid4().hex}"
    admin = create_engine(PG_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
    admin.dispose()
    engine = get_engine(make_url(PG_URL).set(database=name).render_as_string(hide_password=False))
    yield engine
    engine.dispose()


def _run(engine, step, revision: str) -> None:
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        step(config, revision)


def test_fresh_database_migrates_up_down_and_up(pg_engine) -> None:
    for step, revision in ((command.upgrade, "head"), (command.downgrade, "base"), (command.upgrade, "head")):
        _run(pg_engine, step, revision)
    with pg_engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), metadata) == []


def test_data_backfills_and_session_revocation_trigger(pg_engine) -> None:
    _run(pg_engine, command.upgrade, "0036")
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO jobs (kind, payload_json, status, progress, error_message)"
                " VALUES ('pipeline', '{}', 'error', 0, 'exceeded the memory limit')"
            )
        )
        conn.execute(text("INSERT INTO audit_log (method, path, status) VALUES ('GET', '/a', 200)"))
    _run(pg_engine, command.upgrade, "head")
    with pg_engine.begin() as conn:
        assert conn.execute(text("SELECT error_code FROM jobs")).scalar_one() == "out_of_memory"
        assert audit_chain.verify_chain(auth.export_audit_log(conn))
        conn.execute(text("INSERT INTO users (id, name) VALUES (1, 'u')"))
        conn.execute(
            text(
                "INSERT INTO api_tokens (user_id, token_sha256, kind)"
                " VALUES (1, :s, 'session'), (1, :a, 'api')"
            ),
            {"s": "s" * 64, "a": "a" * 64},
        )
        conn.execute(text("UPDATE users SET disabled_at = CURRENT_TIMESTAMP"))
        revoked = dict(conn.execute(text("SELECT kind, revoked_at IS NOT NULL FROM api_tokens")).all())
        assert revoked == {"session": True, "api": False}
