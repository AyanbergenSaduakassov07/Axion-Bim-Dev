"""Acceptance checks for P21 team login using the real SQLite and HTTP boundaries."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from typer.testing import CliRunner

from axiom import auth
from axiom.api import create_app
from axiom.cli import app as cli
from axiom.config import Settings
from axiom.repo.db import alembic_config, get_engine, migrate
from axiom.repo.tables import api_tokens, invites, users
from axiom.services import auth as accounts

V1 = "/api/v1"
PASSWORD = "a-password-for-tests"
NEW_PASSWORD = "the-replacement-password"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    app = create_app(Settings(tmp_path, f"sqlite:///{tmp_path / 'team.db'}", auth=True), run_jobs=False)
    with TestClient(app) as test_client:
        yield test_client


def _login(client: TestClient, name: str = "owner", password: str = PASSWORD):
    return client.post(f"{V1}/auth/login", json={"name": name, "password": password})


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _account(client: TestClient, name: str) -> tuple[int, dict[str, str]]:
    engine = client.app.state.engine
    user_id = accounts.create_user(engine, name)
    return user_id, _headers(accounts.issue_token(engine, user_id, max_days=90))


def _password(client: TestClient, user_id: int, name: str) -> None:
    accounts.set_password(client.app.state.engine, user_id, name, PASSWORD)


def _utc(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


def test_password_hash_round_trip_and_salt() -> None:
    first, second = auth.hash_password(PASSWORD), auth.hash_password(PASSWORD)
    assert first.startswith("scrypt$32768$8$1$") and first != second
    assert auth.verify_password(PASSWORD, first)
    assert not auth.verify_password(NEW_PASSWORD, first)
    assert not auth.verify_password(PASSWORD, "invalid")


@pytest.mark.parametrize("length", [11, 12, 128, 129])
def test_password_policy_length(length: int) -> None:
    if length in {12, 128}:
        auth.validate_password("owner", "p" * length)
    else:
        with pytest.raises(ValueError):
            auth.validate_password("owner", "p" * length)


def test_password_policy_rejects_name() -> None:
    with pytest.raises(ValueError):
        auth.validate_password(PASSWORD, PASSWORD)


def test_login_returns_session_and_uniform_failures(client: TestClient) -> None:
    user_id, _ = _account(client, "owner")
    _password(client, user_id, "owner")
    wrong = _login(client, password="wrong")
    unknown = _login(client, name="unknown")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["error"]["code"] == "invalid_credentials"
    result = _login(client)
    assert result.status_code == 200
    payload = result.json()
    assert payload["user"] == {"id": user_id, "name": "owner"}
    assert (
        timedelta(hours=11, minutes=59)
        < _utc(payload["expires_at"]) - datetime.now(UTC)
        <= timedelta(hours=12)
    )
    assert client.get(f"{V1}/me", headers=_headers(payload["token"])).json() == {
        "id": user_id,
        "name": "owner",
        "auth": "on",
    }


@pytest.mark.parametrize(("limit", "name_count"), [(5, 1), (20, 21)])
def test_login_throttles_by_name_and_ip(client: TestClient, limit: int, name_count: int) -> None:
    for index in range(limit):
        assert _login(client, str(index % name_count), "wrong").status_code == 401
    response = _login(client, str(limit % name_count), "wrong")
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "too_many_attempts"
    assert 1 <= int(response.headers["Retry-After"]) <= 900


def test_disabled_user_cannot_sign_in_and_sessions_are_revoked(client: TestClient) -> None:
    user_id, _ = _account(client, "owner")
    _password(client, user_id, "owner")
    token = _login(client).json()["token"]
    with client.app.state.engine.begin() as conn:
        conn.execute(users.update().where(users.c.id == user_id).values(disabled_at=users.c.created_at))
        revoked = conn.execute(
            select(api_tokens.c.revoked_at).where(api_tokens.c.kind == "session")
        ).scalar_one()
        assert revoked is not None
    assert _login(client).status_code == 401
    assert client.get(f"{V1}/me", headers=_headers(token)).status_code == 401
    with client.app.state.engine.begin() as conn:
        conn.execute(users.update().where(users.c.id == user_id).values(disabled_at=None))
    assert client.get(f"{V1}/me", headers=_headers(token)).status_code == 401


@pytest.mark.parametrize(
    ("age_days", "expires_in", "expected"), [(0, 2, 200), (7, 2, 401), (0, -1, 401), (6, 2, 200)]
)
def test_session_slides_within_hard_cap(
    client: TestClient, age_days: int, expires_in: int, expected: int
) -> None:
    user_id, _ = _account(client, "owner")
    _password(client, user_id, "owner")
    token = _login(client).json()["token"]
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    created = now - timedelta(days=age_days, hours=23 if age_days == 6 else 0)
    expiry = now + timedelta(minutes=expires_in)
    tokens = api_tokens.c
    condition = tokens.token_sha256 == auth.hash_token(token)
    engine = client.app.state.engine
    with engine.begin() as conn:
        conn.execute(api_tokens.update().where(condition).values(created_at=created, expires_at=expiry))
    assert client.get(f"{V1}/me", headers=_headers(token)).status_code == expected
    with engine.connect() as conn:
        stored = conn.execute(select(tokens.expires_at).where(condition)).scalar_one()
    if expected == 401:
        assert stored == expiry
    elif age_days == 6:
        assert stored == created + timedelta(days=7)
    else:
        assert timedelta() <= stored - (now + timedelta(hours=12)) < timedelta(minutes=1)


def test_logout_revokes_presenting_session(client: TestClient) -> None:
    user_id, _ = _account(client, "owner")
    _password(client, user_id, "owner")
    headers = _headers(_login(client).json()["token"])
    assert client.post(f"{V1}/auth/logout", headers=headers).status_code == 204
    assert client.get(f"{V1}/me", headers=headers).status_code == 401


def test_change_password_revokes_other_sessions(client: TestClient) -> None:
    user_id, api_headers = _account(client, "owner")
    _password(client, user_id, "owner")
    headers = _headers(_login(client).json()["token"])
    other = _headers(_login(client).json()["token"])
    url = f"{V1}/me/password"
    assert client.put(url, headers=headers, json={"current": "wrong", "new": NEW_PASSWORD}).status_code == 401
    assert (
        client.put(url, headers=headers, json={"current": PASSWORD, "new": NEW_PASSWORD}).status_code == 204
    )
    assert client.get(f"{V1}/me", headers=other).status_code == 401
    assert client.get(f"{V1}/me", headers=headers).status_code == 200
    assert client.get(f"{V1}/me", headers=api_headers).status_code == 401  # API tokens die with the password
    assert _login(client).status_code == 401
    assert _login(client, password=NEW_PASSWORD).status_code == 200


def test_change_password_is_throttled_and_success_does_not_count(client: TestClient) -> None:
    user_id, api_headers = _account(client, "owner")
    _password(client, user_id, "owner")
    url = f"{V1}/me/password"
    wrong = {"current": "wrong-password-guess", "new": NEW_PASSWORD}
    assert _login(client).status_code == 200  # a success releases its reserved attempt
    for _ in range(5):
        assert client.put(url, headers=api_headers, json=wrong).status_code == 401
    blocked = client.put(url, headers=api_headers, json={"current": PASSWORD, "new": NEW_PASSWORD})
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0


def test_user_passwd_cli_sets_usable_password(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    user_id, _ = _account(client, "owner")
    engine = client.app.state.engine
    monkeypatch.setenv("AXIOM_DB_URL", str(engine.url))
    result = CliRunner().invoke(cli, ["user", "passwd", "owner"], input=f"{PASSWORD}\n{PASSWORD}\n")
    assert result.exit_code == 0, (result.output, result.exception)
    assert PASSWORD not in result.output
    assert _login(client).json()["user"]["id"] == user_id


def test_user_cli_errors_name_the_problem(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _account(client, "owner")
    monkeypatch.setenv("AXIOM_DB_URL", str(client.app.state.engine.url))
    dup = CliRunner().invoke(cli, ["user", "add", "owner"])
    assert dup.exit_code == 1 and "user owner already exists" in dup.output
    missing = CliRunner().invoke(cli, ["user", "passwd", "ghost"])
    assert missing.exit_code == 1 and "no such user: ghost" in missing.output
    short = CliRunner().invoke(cli, ["user", "passwd", "owner"], input="short\nshort\n")
    assert short.exit_code != 0 and "12" in short.output


def test_short_password_rejected_by_api(client: TestClient) -> None:
    user_id, headers = _account(client, "owner")
    _password(client, user_id, "owner")
    reply = client.put(f"{V1}/me/password", headers=headers, json={"current": PASSWORD, "new": "short-pw"})
    assert reply.status_code in (400, 422), reply.text


def test_client_ip_trusts_forwarded_only_from_trusted_proxies() -> None:
    from axiom.api.team import client_ip  # noqa: PLC0415

    xff = "203.0.113.9, 10.0.0.5"
    assert client_ip("10.0.0.2", xff, ()) == "10.0.0.2"
    assert client_ip("198.51.100.1", xff, ("10.0.0.0/24",)) == "198.51.100.1"  # spoof attempt
    assert client_ip("10.0.0.2", xff, ("10.0.0.0/24",)) == "203.0.113.9"
    assert client_ip("10.0.0.2", "6.6.6.6, 203.0.113.9, 10.0.0.5", ("10.0.0.2", "10.0.0.5")) == "203.0.113.9"
    assert client_ip("10.0.0.2", "", ("10.0.0.2",)) == "10.0.0.2"


def test_team_migration_round_trips_legacy_tokens(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    cfg = alembic_config(engine)
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0022")
        user_id = conn.execute(users.insert().values(name="legacy").returning(users.c.id)).scalar_one()
        token = auth.new_token()
        conn.execute(api_tokens.insert().values(user_id=user_id, token_sha256=auth.hash_token(token)))
    migrate(engine)
    with engine.connect() as conn:
        assert conn.execute(select(api_tokens.c.kind, api_tokens.c.expires_at)).one() == ("api", None)
    assert accounts.user_for_token(engine, token, max_days=90) == auth.User(user_id, "legacy")
    expiring = auth.hash_token(auth.new_token())
    session = auth.hash_token(auth.new_token())
    with engine.begin() as conn:
        expires = datetime.now(UTC) + timedelta(hours=1)
        conn.execute(
            api_tokens.insert(),
            [
                {"user_id": user_id, "token_sha256": expiring, "kind": "api", "expires_at": expires},
                {"user_id": user_id, "token_sha256": session, "kind": "session", "expires_at": expires},
            ],
        )
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0022")
        assert not inspect(conn).has_table("invites")
        assert "kind" not in {column["name"] for column in inspect(conn).get_columns("api_tokens")}
        token_rows = dict(conn.execute(select(api_tokens.c.token_sha256, api_tokens.c.revoked_at)).all())
        assert token_rows[auth.hash_token(token)] is None
        assert token_rows[expiring] is not None
        assert token_rows[session] is not None


def test_auth_off_routes_and_project_admin(tmp_path: Path) -> None:
    app = create_app(Settings(tmp_path, f"sqlite:///{tmp_path / 'local.db'}"), run_jobs=False)
    with TestClient(app) as client:
        assert client.get(f"{V1}/me").json() == {"id": None, "name": "local", "auth": "off"}
        for method, path in (
            ("POST", "/auth/login"),
            ("POST", "/auth/logout"),
            ("PUT", "/me/password"),
            ("GET", "/me/tokens"),
            ("POST", "/me/tokens"),
            ("DELETE", "/me/tokens/1"),
            ("GET", "/invites/unknown"),
            ("POST", "/invites/unknown/accept"),
        ):
            response = client.request(method, V1 + path)
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "auth_off"
        pid = client.post(f"{V1}/projects", json={"name": "Local"}).json()["id"]
        path = f"{V1}/projects/{pid}"
        user_id, _ = _account(client, "owner")
        assert client.put(f"{path}/members/{user_id}", json={"role": "owner"}).status_code == 200
        assert client.get(f"{path}/members").json()[0]["user_id"] == user_id
        assert client.post(f"{path}/invites", json={"role": "editor"}).status_code == 201
        assert len(client.get(f"{path}/invites").json()) == 1
        assert client.get(f"{path}/audit-log").json()[0]["user_id"] is None


@pytest.fixture
def project(client: TestClient) -> tuple[str, int, dict[str, str]]:
    owner, headers = _account(client, "owner")
    response = client.post(f"{V1}/projects", headers=headers, json={"name": "Station"})
    assert response.status_code == 201
    return f"{V1}/projects/{response.json()['id']}", owner, headers


def _invite(client: TestClient, project: tuple[str, int, dict[str, str]], role: str = "editor") -> dict:
    url, _, headers = project
    response = client.post(f"{url}/invites", headers=headers, json={"role": role})
    assert response.status_code == 201
    return response.json()


@pytest.mark.parametrize("existing", [False, True])
def test_accept_invite_grants_membership(
    client: TestClient, project: tuple[str, int, dict[str, str]], existing: bool
) -> None:
    invite = _invite(client, project)
    code = invite["code"]
    url = f"{V1}/invites/{code}"
    assert len(code) == 47 and code.startswith("axi_")
    listing = client.get(f"{project[0]}/invites", headers=project[2]).json()
    assert len(listing) == 1 and set(listing[0]) == {"id", "role", "created_at", "expires_at", "created_by"}
    assert listing[0]["created_by"] == project[1]
    preview = client.get(url)
    assert preview.status_code == 200
    assert preview.json() == {"project_name": "Station", "role": "editor", "expires_at": invite["expires_at"]}
    if existing:
        user_id, headers = _account(client, "colleague")
        result = client.post(f"{url}/accept", headers=headers)
    else:
        result = client.post(f"{url}/accept", json={"name": "colleague", "password": PASSWORD})
        user_id = accounts.user_id_for_name(client.app.state.engine, "colleague")
    assert result.status_code == 200
    grant = result.json()
    assert grant["user"] == {"id": user_id, "name": "colleague"}
    assert project[0].endswith(f"/{grant['project_id']}")
    assert client.get(f"{V1}/me", headers=_headers(grant["token"])).status_code == 200
    members = client.get(f"{project[0]}/members", headers=_headers(grant["token"])).json()
    assert {row["name"]: row["role"] for row in members} == {"owner": "owner", "colleague": "editor"}
    assert client.get(f"{project[0]}/invites", headers=project[2]).json() == []
    assert client.get(url).status_code == 404
    assert client.post(f"{url}/accept", json={"name": "late", "password": PASSWORD}).status_code == 404


@pytest.mark.parametrize("reason", ["expired", "revoked"])
def test_inactive_invite_uses_same_404(
    client: TestClient, project: tuple[str, int, dict[str, str]], reason: str
) -> None:
    invite = _invite(client, project)
    if reason == "expired":
        table = invites
        with client.app.state.engine.begin() as conn:
            conn.execute(
                table.update().where(table.c.id == invite["id"]).values(expires_at=table.c.created_at)
            )
    else:
        response = client.delete(f"{project[0]}/invites/{invite['id']}", headers=project[2])
        assert response.status_code == 204
    url = f"{V1}/invites/{invite['code']}"
    missing = client.get(f"{V1}/invites/unknown")
    peek = client.get(url)
    accept = client.post(f"{url}/accept", json={"name": "colleague", "password": PASSWORD})
    assert missing.status_code == peek.status_code == accept.status_code == 404
    assert missing.json() == peek.json() == accept.json()
    assert peek.json()["error"]["code"] == "invite_not_found"
    assert client.get(f"{project[0]}/invites", headers=project[2]).json() == []


def test_accept_invite_name_taken_and_invalid_password_leave_invite_open(
    client: TestClient, project: tuple[str, int, dict[str, str]]
) -> None:
    invite = _invite(client, project)
    url = f"{V1}/invites/{invite['code']}/accept"
    response = client.post(url, json={"name": "owner", "password": PASSWORD})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "name_taken"
    assert client.post(url, json={"name": "colleague", "password": "short"}).status_code == 422
    assert client.post(url, json={"name": "colleague", "password": PASSWORD}).status_code == 200


def test_member_role_change_removal_and_last_owner(
    client: TestClient, project: tuple[str, int, dict[str, str]]
) -> None:
    url, owner, headers = project
    own = f"{url}/members/{owner}"
    for response in (
        client.put(own, headers=headers, json={"role": "viewer"}),
        client.delete(own, headers=headers),
    ):
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "last_owner"
    colleague, colleague_headers = _account(client, "colleague")
    target = f"{url}/members/{colleague}"
    accounts.set_member(client.app.state.engine, int(url.rsplit("/", 1)[-1]), colleague, "viewer")
    assert client.put(target, headers=headers, json={"role": "owner"}).status_code == 200
    assert client.put(own, headers=colleague_headers, json={"role": "editor"}).status_code == 200
    assert client.delete(own, headers=colleague_headers).status_code == 204
    assert client.get(f"{url}/members", headers=headers).status_code == 404


def test_personal_tokens_are_scoped_expiring_and_only_disclosed_on_create(client: TestClient) -> None:
    _, headers = _account(client, "owner")
    _, outsider = _account(client, "outsider")
    url = f"{V1}/me/tokens"
    response = client.post(url, headers=headers, json={"label": "script", "days": 1})
    assert response.status_code == 201
    created = response.json()
    assert set(created) == {"id", "token", "expires_at"} and created["token"].startswith("axm_")
    expires_at = datetime.fromisoformat(created["expires_at"]).replace(tzinfo=UTC)
    assert timedelta(hours=23) < expires_at - datetime.now(UTC) <= timedelta(days=1)
    for days in (0, 366):
        assert client.post(url, headers=headers, json={"label": "script", "days": days}).status_code == 422
    listing = client.get(url, headers=headers)
    assert created["token"] not in listing.text
    selected = next(row for row in listing.json() if row["id"] == created["id"])
    assert set(selected) == {"id", "label", "kind", "created_at", "last_used_at", "expires_at"}
    assert selected["label"] == "script" and selected["kind"] == "api"
    path = f"{url}/{created['id']}"
    assert client.delete(path, headers=outsider).status_code == 404
    assert client.get(f"{V1}/me", headers=_headers(created["token"])).status_code == 200
    assert client.delete(path, headers=headers).status_code == 204
    assert client.get(f"{V1}/me", headers=_headers(created["token"])).status_code == 401


def test_team_actions_are_audited_without_invite_codes(
    client: TestClient, project: tuple[str, int, dict[str, str]]
) -> None:
    url, owner, headers = project
    _password(client, owner, "owner")
    assert _login(client).status_code == 200
    assert _login(client, password="wrong").status_code == 401
    invited = _invite(client, project)
    code = invited["code"]
    invite = f"{V1}/invites/{code}"
    accepted = client.post(f"{invite}/accept", json={"name": "colleague", "password": PASSWORD}).json()
    assert client.get(invite).status_code == 404
    member = f"{url}/members/{accepted['user']['id']}"
    assert client.put(member, headers=headers, json={"role": "viewer"}).status_code == 200
    token = client.post(f"{V1}/me/tokens", headers=headers, json={"label": "script"}).json()
    assert client.delete(f"{V1}/me/tokens/{token['id']}", headers=headers).status_code == 204
    audit = client.get(f"{url}/audit-log", headers=headers, params={"limit": 3}).json()
    assert [(row["method"], row["status"]) for row in audit] == [("PUT", 200), ("POST", 200), ("POST", 201)]
    engine = client.app.state.engine
    rows = accounts.list_audit_log(engine)
    logged = {(row["method"], row["path"], row["status"], row["user_id"]) for row in rows}
    assert {
        ("POST", f"{V1}/auth/login", 200, owner),
        ("POST", f"{V1}/auth/login", 401, None),
        ("GET", f"{V1}/invites/{{code}}", 404, None),
        ("POST", f"{V1}/me/tokens", 201, owner),
        ("DELETE", f"{V1}/me/tokens/{token['id']}", 204, owner),
    } <= logged
    assert all(code not in row["path"] and token["token"] not in row["path"] for row in rows)
    with engine.connect() as conn:
        row = conn.execute(select(invites)).one()
        assert row.code_sha256 != code and code not in row
