"""W70 role and concurrency fixes."""

import io
import os
import threading
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import select

from axiom.api import clash as clash_api
from axiom.config import Settings
from axiom.repo import audit_chain
from axiom.repo.db import get_engine, migrate, write_transaction
from axiom.repo.tables import audit_log, jobs, metadata, users
from axiom.services import auth, copilot, ids_library, issues, projects, uploads
from tests.test_calculations import API, Register, register  # noqa: F401 - fixture

KEY = "a" * 40
IDS = Path(__file__).parents[1] / "examples" / "ids" / "structural-basic.ids"


def _bcf(status: str, comment_author: str = "bob") -> bytes:
    guid = str(uuid.UUID(int=7))
    markup = (
        f'<Markup><Topic Guid="{guid}" TopicStatus="{status}"><Title>Door swing</Title>'
        f'<Comments><Comment Guid="{uuid.UUID(int=8)}"><Date>2026-12-01T10:00:00Z</Date>'
        f"<Author>{comment_author}</Author><Comment>looks fine</Comment></Comment>"
        "</Comments></Topic></Markup>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("bcf.version", '<Version VersionId="3.0"/>')
        z.writestr(f"{guid}/markup.bcf", markup)
    return out.getvalue()


def _issues(r: Register, actor: str, **body: object):
    url = f"{API}/models/{r.model_id}/issues"
    return r.client.put(url, json={"identity_keys": [KEY], **body}, headers=r.headers[actor])


def _import(r: Register, actor: str, data: bytes):
    url = f"{API}/models/{r.model_id}/issues/bcf"
    return r.client.post(
        url, files={"file": ("x.bcf", data)}, data={"author": "mallory"}, headers=r.headers[actor]
    )


def _history(r: Register, key: str = KEY) -> list[dict]:
    url = f"{API}/models/{r.model_id}/issues/{key}/history"
    return r.client.get(url, headers=r.headers["owner"]).json()


def test_accepting_and_unaccepting_need_approve(register: Register) -> None:  # noqa: F811
    assert _issues(register, "editor", state="accepted").status_code == 403
    assert _history(register) == []
    assert _issues(register, "owner", state="accepted").status_code == 200
    assert _issues(register, "editor", state="open").status_code == 403
    assert _issues(register, "editor", note="seen").status_code == 200
    assert _issues(register, "editor", state="accepted").status_code == 200  # no change


def test_bcf_import_cannot_waive_without_approve(register: Register) -> None:  # noqa: F811
    assert _import(register, "editor", _bcf("Accepted")).status_code == 403
    url = f"{API}/models/{register.model_id}/issues"
    assert register.client.get(url, headers=register.headers["owner"]).json() == []
    assert _import(register, "owner", _bcf("Accepted")).status_code == 200
    assert _import(register, "editor", _bcf("Open")).status_code == 403


def test_history_author_is_the_signed_in_user(register: Register) -> None:  # noqa: F811
    assert _issues(register, "editor", state="disputed", author="owner").status_code == 200
    assert {h["author"] for h in _history(register)} == {"editor"}
    data = _bcf("Open", comment_author="owner")
    assert _import(register, "editor", data).status_code == 200
    assert _import(register, "editor", data).json()["comments_added"] == 0
    url = f"{API}/models/{register.model_id}/issues"
    rows = register.client.get(url, headers=register.headers["owner"]).json()
    (key,) = [i["identity_key"] for i in rows if i["identity_key"] != KEY]
    hist = _history(register, key)
    assert [h["author"] for h in hist if h["field"] == "comment"] == ["owner (imported)"]
    assert {h["author"] for h in hist if h["field"] in ("state", "note")} == {"editor"}


def test_clash_issue_author_is_the_signed_in_user(monkeypatch) -> None:
    seen = {}
    monkeypatch.setattr(clash_api.clash, "to_issues", lambda db, run, **kw: seen.update(kw) or 0)
    body = clash_api.ClashIssuesIn(clash_keys=["a"], author="mallory")
    clash_api.clash_to_issues(None, 1, body, auth.User(1, "real"))
    assert seen["author"] == "real"
    clash_api.clash_to_issues(None, 1, body, None)
    assert seen["author"] == "mallory"


def test_approval_needs_a_third_person_with_approve(register: Register) -> None:  # noqa: F811
    register.add_owner("boss")
    cid = register.create()["id"]  # authored by owner
    assert register.patch(cid, "boss", status="checked").status_code == 200
    assert register.patch(cid, "editor", status="approved").status_code == 403
    assert register.patch(cid, "owner", status="approved").status_code == 409  # author
    assert register.patch(cid, "boss", status="approved").status_code == 409  # checker
    assert register.patch(cid, "editor", title="x").status_code == 200
    assert register.patch(cid, "editor", status="checked").status_code == 409  # edited the draft
    assert register.patch(cid, "boss", status="checked").status_code == 200
    register.add_owner("lead")
    assert register.patch(cid, "lead", status="approved").status_code == 200
    item = f"{register.path}/{cid}"
    editor = register.headers["editor"]
    assert register.client.delete(item, headers=editor).status_code == 403
    assert register.patch(cid, "editor", title="y").status_code == 403  # else edit, then delete
    files = {"file": ("a.txt", b"x")}
    assert register.client.post(f"{item}/files", files=files, headers=editor).status_code == 403
    assert register.client.delete(item, headers=register.headers["owner"]).status_code == 204


def test_contributors_cannot_review_even_after_reset(register: Register) -> None:  # noqa: F811
    register.add_owner("boss")
    register.add_owner("lead")
    cid = register.create()["id"]
    files = {"file": ("a.txt", b"x")}
    url = f"{register.path}/{cid}/files"
    assert register.client.post(url, files=files, headers=register.headers["boss"]).status_code == 201
    assert register.patch(cid, "boss", status="checked").status_code == 409  # attached
    assert register.patch(cid, "editor", title="x").status_code == 200
    assert register.patch(cid, "lead", status="checked").status_code == 200
    assert register.patch(cid, "boss", status="approved").status_code == 409
    assert register.patch(cid, "lead", title="y").status_code == 200  # reset; now lead contributed too
    assert register.patch(cid, "lead", status="checked").status_code == 409
    assert register.patch(cid, "editor", status="checked").status_code == 409  # survives the reset


@pytest.mark.parametrize("first", ["owner", "editor"])
def test_waiver_check_and_write_are_atomic(register: Register, first: str, monkeypatch) -> None:  # noqa: F811
    engine = register.client.app.state.engine
    calls = {
        "owner": lambda: issues.update(engine, register.model_id, [KEY], {"state": "accepted"}),
        "editor": lambda: issues.update(
            engine, register.model_id, [KEY], {"state": "in_progress"}, may_waive=False
        ),
    }
    second = "editor" if first == "owner" else "owner"
    refused = []

    def run_second() -> None:
        try:
            calls[second]()
        except issues.WaiverForbidden:
            refused.append(second)

    thread = threading.Thread(target=run_second)
    current = issues.repo.current

    def racing_current(*args):
        rows = current(*args)
        if not thread.ident:
            thread.start()
            thread.join(0.5)
        return rows

    monkeypatch.setattr(issues.repo, "current", racing_current)
    calls[first]()
    thread.join()
    (row,) = issues.list_issues(engine, register.model_id)
    assert row["state"] == "accepted"
    assert refused == (["editor"] if first == "owner" else [])


def test_ids_add_survives_a_concurrent_project_delete(tmp_path: Path, monkeypatch) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'i.db'}")
    migrate(engine)
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'i.db'}")
    old, new = projects.create_project(engine, "old"), projects.create_project(engine, "new")
    ids_library.add(engine, settings, old, io.BytesIO(IDS.read_bytes()), filename="a.ids", name="a")
    thread = threading.Thread(target=projects.delete_project, args=(engine, settings.files_dir, old))
    insert_entry = ids_library.repo.insert_entry

    def racing_insert(*args) -> None:
        thread.start()
        thread.join(0.5)
        insert_entry(*args)

    monkeypatch.setattr(ids_library.repo, "insert_entry", racing_insert)
    entry = ids_library.add(engine, settings, new, io.BytesIO(IDS.read_bytes()), filename="a.ids", name="a")
    thread.join()
    assert (settings.files_dir / f"{entry['ids_hash']}.ids").exists()


def test_upload_rechecks_the_ids_file_under_the_lock(register: Register, monkeypatch) -> None:  # noqa: F811
    state = register.client.app.state
    ids_hash = uploads.accept_ids(state.settings, io.BytesIO(IDS.read_bytes()), "a.ids")
    prepare = uploads._prepare_ifc

    def deleted_meanwhile(*args):
        (state.settings.files_dir / f"{ids_hash}.ids").unlink()
        return prepare(*args)

    monkeypatch.setattr(uploads, "_prepare_ifc", deleted_meanwhile)
    ifc = io.BytesIO(b"ISO-10303-21;\nHEADER;\nENDSEC;\n")
    with pytest.raises(uploads.InvalidUpload, match="ids_hash"):
        uploads.accept_revision(
            state.engine, state.settings, register.model_id, ifc, "m.ifc",
            stage="design", ids_hash=ids_hash,
        )  # fmt: skip


def test_demoted_owner_cannot_mint_an_invite(register: Register) -> None:  # noqa: F811
    with pytest.raises(auth.TeamError) as refused:  # the role changed after the route's admin check
        auth.create_invite(
            register.client.app.state.engine, register.project_id, "owner", register.users["editor"]
        )
    assert refused.value.status == 403


@pytest.mark.parametrize("how", ["demote", "remove"])
def test_leaving_owner_loses_open_invites(register: Register, how: str) -> None:  # noqa: F811
    register.add_owner("boss")
    url = f"{API}/projects/{register.project_id}"
    owner = register.headers["owner"]
    code = register.client.post(
        f"{url}/invites", json={"role": "owner"}, headers=register.headers["boss"]
    ).json()["code"]
    kept = register.client.post(f"{url}/invites", json={"role": "viewer"}, headers=owner).json()
    member = f"{url}/members/{register.users['boss']}"
    if how == "demote":
        assert register.client.put(member, json={"role": "editor"}, headers=owner).status_code == 200
    else:
        assert register.client.delete(member, headers=owner).status_code == 204
    assert register.client.get(f"{API}/invites/{code}").status_code == 404
    assert [i["id"] for i in register.client.get(f"{url}/invites", headers=owner).json()] == [kept["id"]]


def test_put_member_does_not_reveal_or_add_strangers(register: Register) -> None:  # noqa: F811
    url = f"{API}/projects/{register.project_id}/members"
    owner = register.headers["owner"]
    stranger = register.client.put(
        f"{url}/{register.users['outsider']}", json={"role": "viewer"}, headers=owner
    )
    nobody = register.client.put(f"{url}/999999", json={"role": "viewer"}, headers=owner)
    assert stranger.status_code == nobody.status_code == 404
    assert stranger.json() == nobody.json()
    assert len(register.client.get(url, headers=owner).json()) == 3


def test_copilot_limit_is_per_user_with_a_global_ceiling() -> None:
    limit = copilot.Limiter(per_window=1, window_s=60, total_running=2, total_per_window=3)
    with limit.slot(1):
        with pytest.raises(copilot.CopilotBusyError), limit.slot(1):
            pass
        with limit.slot(2), pytest.raises(copilot.CopilotBusyError), limit.slot(3):
            pass  # two already running
    with pytest.raises(copilot.CopilotBusyError), limit.slot(1):
        pass  # user 1 spent their minute
    with limit.slot(3):
        pass
    with pytest.raises(copilot.CopilotBusyError), limit.slot(4):
        pass  # everyone's minute is spent


def test_delete_project_keeps_a_blob_claimed_meanwhile(tmp_path: Path, monkeypatch) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'd.db'}")
    migrate(engine)
    files = tmp_path / "files"
    files.mkdir()
    blob = files / "abc.ifc"
    blob.write_text("ifc")
    pid = projects.create_project(engine, "p")
    monkeypatch.setattr(projects.repo, "project_file_shas", lambda conn, p: {"abc"})

    def upload() -> None:  # what enqueue_upload does: register the job and publish under the writer lock
        with write_transaction(engine) as conn:
            conn.execute(
                jobs.insert().values(kind="pipeline", status="queued", payload_json={"file_sha256": "abc"})
            )
            if not blob.exists():
                blob.write_text("ifc")

    thread = threading.Thread(target=upload)
    glob = Path.glob

    def racing_glob(self: Path, pattern: str):
        if not thread.ident:
            thread.start()
            thread.join(0.5)
        return glob(self, pattern)

    monkeypatch.setattr(Path, "glob", racing_glob)
    projects.delete_project(engine, files, pid)
    thread.join()
    assert blob.exists()


@pytest.mark.skipif(not os.getenv("AXIOM_TEST_PG_URL"), reason="set AXIOM_TEST_PG_URL to a disposable db")
def test_audit_chain_does_not_fork_on_postgres() -> None:
    engine = get_engine(os.environ["AXIOM_TEST_PG_URL"])
    # Only the two tables the chain needs, so this does not depend on the migration history.
    metadata.drop_all(engine, tables=[audit_log, users])
    metadata.create_all(engine, tables=[users, audit_log])

    def write(_: int) -> None:
        auth.record(engine, user_id=None, method="POST", path="/x", project_id=None, status=200)

    with ThreadPoolExecutor(16) as pool:
        list(pool.map(write, range(400)))
    with engine.connect() as conn:
        rows = conn.execute(select(audit_log).order_by(audit_log.c.id)).mappings().all()
    previous = [r["previous_hash"] for r in rows]
    assert len(previous) == len(set(previous))
    assert previous[1:] == [r["entry_hash"] for r in rows[:-1]]
    assert all(r["entry_hash"] == audit_chain.entry_digest(r, r["previous_hash"]) for r in rows)
