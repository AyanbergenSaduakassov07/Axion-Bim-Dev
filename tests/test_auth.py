import csv
import json
import re
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from typer.testing import CliRunner

from axiom import auth
from axiom.cli import app
from axiom.repo import tables
from axiom.repo.db import get_engine, migrate
from axiom.services import auth as service
from axiom.services import projects


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    db = get_engine(f"sqlite:///{tmp_path / 'auth.db'}")
    migrate(db)
    try:
        yield db
    finally:
        db.dispose()


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (None, ()),
        ("viewer", ("read",)),
        ("editor", ("read", "write")),
        ("owner", ("read", "write", "approve", "admin")),
    ],
)
def test_allows_requires_the_minimum_role(role: auth.Role | None, expected: tuple[str, ...]) -> None:
    actions: tuple[auth.Action, ...] = ("read", "write", "approve", "admin")
    assert tuple(action for action in actions if auth.allows(role, action)) == expected


def test_create_user_rejects_invalid_or_duplicate_names(engine: Engine) -> None:
    name = "a" * 80
    service.create_user(engine, name)
    for invalid in ("", "a" * 81, name):
        with pytest.raises(ValueError):
            service.create_user(engine, invalid)


def test_token_storage_contains_only_hash_and_use_updates_timestamp(engine: Engine) -> None:
    user_id = service.create_user(engine, "Ayan")
    token = service.issue_token(engine, user_id, "laptop", max_days=90)
    assert re.fullmatch(r"axm_[A-Za-z0-9_-]{43}", token)
    assert auth.hash_token(token) == sha256(token.encode()).hexdigest()
    with engine.connect() as conn:
        row = conn.execute(select(tables.api_tokens)).one()
        assert row.token_sha256 == sha256(token.encode()).hexdigest()
        assert token not in row
        assert row.label == "laptop"
        assert row.last_used_at is None

    assert service.user_for_token(engine, token, max_days=90) == auth.User(user_id, "Ayan")

    with engine.connect() as conn:
        assert conn.execute(select(tables.api_tokens.c.last_used_at)).scalar_one() is not None


@pytest.mark.parametrize("reason", ["unknown", "revoked", "disabled"])
def test_token_lookup_rejects_inactive_credentials(engine: Engine, reason: str) -> None:
    user_id = service.create_user(engine, "Ayan")
    token = service.issue_token(engine, user_id, max_days=90)
    if reason == "unknown":
        token = auth.new_token()
    elif reason == "revoked":
        with engine.connect() as conn:
            token_id = conn.execute(select(tables.api_tokens.c.id)).scalar_one()
        service.revoke_token(engine, token_id)
    else:
        with engine.begin() as conn:
            conn.execute(tables.users.update().values(disabled_at=tables.users.c.created_at))

    assert service.user_for_token(engine, token, max_days=90) is None
    with engine.connect() as conn:
        assert conn.execute(select(tables.api_tokens.c.last_used_at)).scalar_one() is None


def test_membership_upsert_and_removal(engine: Engine) -> None:
    user_id = service.create_user(engine, "Ayan")
    project_id = projects.create_project(engine, "Station")
    assert service.role_in(engine, user_id, project_id) is None
    service.set_member(engine, project_id, user_id, "viewer")
    assert service.role_in(engine, user_id, project_id) == "viewer"
    service.set_member(engine, project_id, user_id, "owner")
    assert service.role_in(engine, user_id, project_id) == "owner"
    assert service.member_project_ids(engine, user_id) == [project_id]
    service.set_member(engine, project_id, service.create_user(engine, "Second owner"), "owner")
    service.remove_member(engine, project_id, user_id)
    assert service.role_in(engine, user_id, project_id) is None
    assert service.member_project_ids(engine, user_id) == []


def test_audit_log_appends_and_filters_newest_first(engine: Engine) -> None:
    user_id = service.create_user(engine, "Ayan")
    project_id = projects.create_project(engine, "Station")
    service.record(
        engine,
        user_id=user_id,
        method="POST",
        path="/first",
        project_id=project_id,
        status=201,
        action="write",
        detail="created",
    )
    service.record(engine, user_id=None, method="GET", path="/second", project_id=None, status=401)

    assert [row["path"] for row in service.list_audit_log(engine)] == ["/second", "/first"]
    assert service.list_audit_log(engine, limit=1)[0]["user_id"] is None
    (row,) = service.list_audit_log(engine, project_id=project_id)
    assert {
        key: row[key] for key in ("user_id", "method", "path", "project_id", "status", "action", "detail")
    } == {
        "user_id": user_id,
        "method": "POST",
        "path": "/first",
        "project_id": project_id,
        "status": 201,
        "action": "write",
        "detail": "created",
    }


def test_user_cli_happy_path(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AXIOM_DB_URL", str(engine.url))
    project_id = projects.create_project(engine, "Station")
    runner = CliRunner()

    def run(*args: str) -> str:
        result = runner.invoke(app, ["user", *args])
        assert result.exit_code == 0, (result.output, result.exception)
        return result.stdout.strip()

    run("add", "Ayan")
    token = run("token", "Ayan", "--label", "laptop")
    assert re.fullmatch(r"axm_[A-Za-z0-9_-]{43}", token)
    user = service.user_for_token(engine, token, max_days=90)
    assert user is not None and user.name == "Ayan"
    run("member", "Station", "Ayan", "editor")
    assert service.role_in(engine, user.id, project_id) == "editor"
    service.record(engine, user_id=user.id, method="POST", path="/example", project_id=project_id, status=200)
    service.record(engine, user_id=None, method="POST", path="/other", project_id=None, status=401)
    assert [row["path"] for row in json.loads(run("log", "--project", "Station"))] == ["/example"]
    assert [row["path"] for row in json.loads(run("log"))] == ["/other", "/example"]
    with engine.connect() as conn:
        token_id = conn.execute(select(tables.api_tokens.c.id)).scalar_one()
    run("revoke", str(token_id))
    assert service.user_for_token(engine, token, max_days=90) is None


def test_user_export_log_writes_all_entries_oldest_first(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("AXIOM_DB_URL", str(engine.url))
    project_id = projects.create_project(engine, "Station")
    for index in range(150):  # more than the 100-row `user log` window
        service.record(
            engine, user_id=None, method="GET", path=f"/{index}", project_id=project_id, status=200
        )
    service.record(engine, user_id=None, method="GET", path="/other", project_id=None, status=401)
    runner = CliRunner()

    jsonl = tmp_path / "log.jsonl"
    result = runner.invoke(app, ["user", "export-log", "-o", str(jsonl), "--project", "Station"])
    assert result.exit_code == 0, (result.output, result.exception)
    rows = [json.loads(line) for line in jsonl.read_text().splitlines()]
    assert [row["path"] for row in rows] == [f"/{index}" for index in range(150)]

    csv_path = tmp_path / "log.csv"
    result = runner.invoke(app, ["user", "export-log", "-o", str(csv_path), "--format", "csv"])
    assert result.exit_code == 0, (result.output, result.exception)
    with csv_path.open(newline="") as handle:
        table = list(csv.DictReader(handle))
    assert len(table) == 151 and table[-1]["path"] == "/other" and table[-1]["status"] == "401"

    future = tmp_path / "future.jsonl"
    result = runner.invoke(app, ["user", "export-log", "-o", str(future), "--since", "2999-01-01"])
    assert result.exit_code == 0 and future.read_text() == ""
    past = tmp_path / "past.jsonl"
    result = runner.invoke(app, ["user", "export-log", "-o", str(past), "--since", "2000-01-01"])
    assert result.exit_code == 0 and len(past.read_text().splitlines()) == 151
