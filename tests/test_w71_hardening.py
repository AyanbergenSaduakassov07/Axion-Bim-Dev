"""W71: quota on every project blob, parsing outside the API process, child lifetime, delete locking."""

import io
import os
import signal
import subprocess
import sys
import threading
import time
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

import pytest

from axiom.batch import run_batch
from axiom.config import Settings
from axiom.edit.operations import SetProperty
from axiom.jobs import isolated
from axiom.repo.db import get_engine, migrate
from axiom.services import bcf_import, calculations, edits, ids_library, jobs, projects, revisions, uploads
from tests.test_api import IDS, V1, client  # noqa: F401  (client is a fixture)
from tests.test_bcf_import import _foreign_bcf
from tests.test_edits_service import _op, model  # noqa: F401  (model is a fixture)

ROOT = Path(__file__).parents[1]


def _store(tmp_path) -> tuple[object, Settings, int]:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'a.db'}", project_quota_mb=1)
    engine = get_engine(settings.db_url)
    migrate(engine)
    return engine, settings, projects.create_project(engine, "P")


def _calculation(engine, project_id: int) -> int:
    values = {"title": "t", "discipline": "structural", "method": "m", "clause": ""}
    values |= {"element_global_ids": [], "results_json": []}
    return calculations.create(engine, project_id, None, values)["id"]


def test_attach_stays_inside_the_project_quota(tmp_path):
    engine, settings, project = _store(tmp_path)
    calc = _calculation(engine, project)

    def attach(data: bytes) -> None:
        calculations.attach(engine, settings, project, calc, None, src=io.BytesIO(data), filename="a.pdf")

    attach(b"a" * 700_000)
    attach(b"a" * 700_000)  # the same blob again adds no bytes
    with pytest.raises(uploads.QuotaExceededError):
        attach(b"b" * 700_000)
    assert len(list((settings.files_dir / "calculations").iterdir())) == 1
    assert not list(settings.files_dir.glob(".upload-*"))


def test_ids_library_add_stays_inside_the_project_quota(tmp_path):
    engine, settings, project = _store(tmp_path)
    calc = _calculation(engine, project)
    calculations.attach(
        engine, settings, project, calc, None, src=io.BytesIO(b"a" * 1024 * 1024), filename="a.pdf"
    )
    with pytest.raises(uploads.QuotaExceededError):
        ids_library.add(engine, settings, project, io.BytesIO(IDS.read_bytes()), filename="s.ids", name="s")
    assert ids_library.list_entries(engine, project) == []
    assert not list(settings.files_dir.glob("*.ids"))


def test_delete_project_takes_the_writer_lock_first_and_removes_attachments(tmp_path, monkeypatch):
    engine, settings, project = _store(tmp_path)
    calc = _calculation(engine, project)
    calculations.attach(engine, settings, project, calc, None, src=io.BytesIO(b"doc"), filename="a.pdf")
    other = projects.create_project(engine, "Q")
    writer, done = [], []

    def enqueue() -> None:
        jobs.enqueue(engine, "compare", {"project_id": other})
        done.append(True)

    def racing_read(conn, project_id):
        writer.append(threading.Thread(target=enqueue))
        writer[0].start()
        writer[0].join(0.5)  # it must wait for the delete, not commit in the middle of it
        assert not done
        return set()

    monkeypatch.setattr(projects.repo, "ids_hashes", racing_read)
    projects.delete_project(engine, settings.files_dir, project)
    writer[0].join(10)
    assert done == [True]
    assert not list((settings.files_dir / "calculations").iterdir())


def _boom(*_args, **_kwargs):
    raise AssertionError("parsed in the API process")


def test_xlsx_schedule_is_parsed_outside_the_api_process(client, ifc_path, monkeypatch):  # noqa: F811
    from openpyxl import Workbook  # noqa: PLC0415

    from axiom import schedules  # noqa: PLC0415
    from axiom.api import rooms as rooms_api  # noqa: PLC0415
    from tests.test_api import _model, _upload  # noqa: PLC0415

    model_id = _model(client)
    _upload(client, model_id, ifc_path("clean"))
    revision = client.get(f"{V1}/models/{model_id}/revisions").json()[0]["id"]
    book = Workbook()
    book.active.append(["number", "name", "area_m2"])
    book.active.append(["1", "Room", 1])
    data = io.BytesIO()
    book.save(data)
    monkeypatch.setattr(schedules, "load_workbook", _boom)
    monkeypatch.setattr(rooms_api, "parse_xlsx_schedule", _boom, raising=False)
    url = f"{V1}/revisions/{revision}/schedule-check/xlsx"
    ok = client.post(url, data={"kind": "rooms"}, files={"file": ("s.xlsx", data.getvalue())})
    assert ok.status_code == 200, ok.text
    bad = client.post(url, data={"kind": "rooms"}, files={"file": ("s.xlsx", b"PK\x03\x04junk")})
    assert bad.status_code == 400, bad.text


def test_bcf_is_parsed_outside_the_api_process(tmp_path, monkeypatch):
    engine, _, project = _store(tmp_path)
    model_id = projects.create_model(engine, project, "ARC")
    monkeypatch.setattr(bcf_import, "parse_bcf", _boom, raising=False)
    assert bcf_import.import_bcf(engine, model_id, _foreign_bcf())["created"] == 1
    with pytest.raises(ValueError, match="not a zip"):
        bcf_import.import_bcf(engine, model_id, b"nope")


def test_edit_preview_and_apply_parse_outside_this_process(model, monkeypatch):  # noqa: F811
    engine, files, model_id, base = model
    settings = Settings(files.parent, engine.url.render_as_string(hide_password=False))
    op: SetProperty = _op(engine, base)
    monkeypatch.setattr(edits.writer, "preview", _boom)
    action = edits.propose(engine, files, model_id, op, proposed_by="user")
    edits.approve(engine, action.id, preview_digest=action.preview_digest)
    monkeypatch.setattr(edits.writer, "apply", _boom)
    monkeypatch.setattr(revisions, "extract", _boom)
    done = edits.apply_isolated(engine, settings, action.id)
    assert done.state == "applied", done.error_detail
    with pytest.raises(edits.EditConflict):
        edits.apply_isolated(engine, settings, action.id)


def test_a_crashed_apply_child_marks_the_action_failed(model, monkeypatch):  # noqa: F811
    engine, files, model_id, base = model
    settings = Settings(files.parent, engine.url.render_as_string(hide_password=False))
    action = edits.propose(engine, files, model_id, _op(engine, base), proposed_by="user")
    edits.approve(engine, action.id, preview_digest=action.preview_digest)
    monkeypatch.setattr(isolated, "run", lambda *a: (None, "the worker crashed", "worker_crashed"))
    done = edits.apply_isolated(engine, settings, action.id)
    assert (done.state, done.error_code) == ("failed", "apply_failed")


def _env_worker(path: Path, report: Path) -> str:
    leaked = [k for k in ("AXIOM_TOKEN", "GEMINI_API_KEY") if k in os.environ]
    if leaked or os.environ.get("AXIOM_DB_URL") != "sqlite:///kept.db":
        raise ValueError(f"environment: {leaked} {os.environ.get('AXIOM_DB_URL')}")
    report.write_text("{}")
    return "accepted"


def test_batch_child_gets_no_secrets_but_keeps_the_database(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_TOKEN", "s3cret")
    monkeypatch.setenv("GEMINI_API_KEY", "s3cret")
    monkeypatch.setenv("AXIOM_DB_URL", "sqlite:///kept.db")
    (tmp_path / "a.ifc").touch()
    code = run_batch(tmp_path, tmp_path / "out", _env_worker)
    assert code == 0, (tmp_path / "out" / "report-0001.json").read_text()


API_PROCESS = """
import sys
from pathlib import Path
from axiom.config import Settings
from axiom.jobs.runner import _run
_run("tests.test_w71_hardening:linger", {"pid_file": sys.argv[1]}, Settings(Path("."), "sqlite://"))
"""


def linger(payload: dict, settings: Settings) -> dict:
    Path(payload["pid_file"]).write_text(str(os.getpid()))
    time.sleep(60)
    return {}


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="POSIX only")
def test_job_child_does_not_outlive_the_api_process(tmp_path):
    pid_file = tmp_path / "pid"
    api = subprocess.Popen(
        [sys.executable, "-c", API_PROCESS, str(pid_file)],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
    )
    child = 0
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and not (pid_file.exists() and pid_file.read_text()):
            time.sleep(0.05)
        child = int(pid_file.read_text())
        api.kill()  # no shutdown handler runs
        api.wait()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and _alive(child):
            time.sleep(0.05)
        assert not _alive(child)
    finally:
        api.kill()
        if child and _alive(child):
            os.kill(child, signal.SIGKILL)


def test_one_user_cannot_hold_every_parse_slot(tmp_path):
    gate, started = tmp_path / "go", tmp_path / "started"

    def call(user: int, n: int, out: list) -> None:
        isolated.requester.set(user)
        try:
            out.append(isolated.call(f"{__name__}:wait_for", gate, started, n))
        except isolated.IsolatedError as error:
            out.append(error.code)

    assert isolated.USER_CHILDREN < isolated.MAX_CHILDREN
    first: list = []
    threads = [threading.Thread(target=call, args=(1, n, first)) for n in range(isolated.USER_CALLERS)]
    for t in threads:
        t.start()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and _starts(started) < isolated.USER_CHILDREN:
        time.sleep(0.05)
    extra: list = []
    call(1, 99, extra)  # over the caller cap: refused at once
    assert extra == ["busy"]
    other: list = []
    second = threading.Thread(target=call, args=(2, 100, other))
    second.start()
    while time.monotonic() < deadline and _starts(started) <= isolated.USER_CHILDREN:
        time.sleep(0.05)
    running = _starts(started)
    gate.touch()
    for t in (*threads, second):
        t.join(30)
    assert running == isolated.USER_CHILDREN + 1  # user 1 holds two slots, user 2 got the third
    assert isinstance(other[0], int)


def _starts(path: Path) -> int:
    return len(path.read_text()) if path.exists() else 0


def wait_for(gate: Path, started: Path, n: int) -> int:
    with started.open("a") as log:
        log.write("x")
    deadline = time.monotonic() + 60
    while not gate.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    return n


def test_a_request_is_attributed_to_its_signed_in_user(tmp_path):
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from axiom.api import create_app  # noqa: PLC0415
    from axiom.api.auth import BearerRoute  # noqa: PLC0415
    from axiom.services import auth  # noqa: PLC0415

    settings = replace(Settings(tmp_path, f"sqlite:///{tmp_path / 'a.db'}"), auth=True)
    app = create_app(settings, run_jobs=False)
    app.router.route_class = BearerRoute
    app.get("/who")(isolated.requester.get)
    with TestClient(app) as c:
        user = auth.create_user(app.state.engine, "ann")
        token = auth.issue_token(app.state.engine, user, max_days=30)
        assert c.get("/who", headers={"Authorization": f"Bearer {token}"}).json() == user


def test_precheck_says_why_the_clash_line_is_not_checked(tmp_path):
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from axiom.api import create_app  # noqa: PLC0415
    from tests.test_precheck import _audit, _clash, _revision  # noqa: PLC0415

    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'a.db'}")
    with TestClient(create_app(settings, run_jobs=False)) as c:
        project = c.post(f"{V1}/projects", json={"name": "Delivery"}).json()["id"]
        model_id = c.post(f"{V1}/projects/{project}/models", json={"name": "ARC"}).json()["id"]
        with c.app.state.engine.begin() as conn:
            revision = _revision(conn, model_id)
            audit = _audit(conn, revision, model_id, {})
            _clash(conn, project, model_id, revision, skipped_count=1, tolerance_m=0.5)
        line = c.get(f"{V1}/audits/{audit}/precheck").json()["lines"][3]
        assert line["status"] == "not_checked"
        assert "Some elements were skipped by the run." in line["evidence"]
        assert "looser tolerance" in line["evidence"]
        assert line["evidence"].endswith("Checks did not complete for hard clashes.")
        ru = c.get(f"{V1}/audits/{audit}/precheck?lang=ru").json()["lines"][3]["evidence"]
        assert "Some elements" not in ru  # no untranslated sentence in a ru or kk card


def test_isolated_run_enforces_caps_and_interactive_timeout(tmp_path, monkeypatch):
    from axiom.jobs import runner  # noqa: PLC0415

    seen_timeouts: list[float] = []
    gate = threading.Event()
    entered = threading.Event()

    def fake_run(target, payload, settings):
        seen_timeouts.append(settings.job_timeout_s)
        entered.set()
        gate.wait(5)
        return ({"ok": True}, None, None)

    monkeypatch.setattr(runner, "_run", fake_run)
    settings = replace(
        Settings(tmp_path, f"sqlite:///{tmp_path / 'a.db'}"),
        job_timeout_s=isolated.INTERACTIVE_TIMEOUT_S + 300,
    )
    def run_as_user() -> None:
        isolated.requester.set(77)
        with suppress(isolated.IsolatedError):
            isolated.run("fake:task", {}, settings)

    isolated.requester.set(77)
    threads = [threading.Thread(target=run_as_user) for _ in range(isolated.USER_CALLERS)]
    for t in threads:
        t.start()
    try:
        assert entered.wait(5)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and len(seen_timeouts) < isolated.USER_CHILDREN:
            time.sleep(0.02)
        assert len(seen_timeouts) == isolated.USER_CHILDREN
        assert all(t == isolated.INTERACTIVE_TIMEOUT_S for t in seen_timeouts)
        with pytest.raises(isolated.IsolatedError) as err:
            isolated.run("fake:task", {}, settings)
        assert err.value.code == "busy"
    finally:
        gate.set()
        for t in threads:
            t.join(5)
        isolated.requester.set(None)


def test_apply_isolated_returns_committed_action_if_child_crashes_after_commit(model, monkeypatch):  # noqa: F811
    engine, files, model_id, base = model
    settings = Settings(files.parent, engine.url.render_as_string(hide_password=False))
    action = edits.propose(engine, files, model_id, _op(engine, base), proposed_by="user")
    edits.approve(engine, action.id, preview_digest=action.preview_digest)

    def commit_then_crash(*_args):
        edits.apply(engine, files, action.id)
        return (None, "the worker crashed", "worker_crashed")

    monkeypatch.setattr(isolated, "run", commit_then_crash)
    done = edits.apply_isolated(engine, settings, action.id)
    assert done.state == "applied"
    assert done.result_revision_id is not None


def test_apply_isolated_preserves_precondition_and_unsupported_errors(model, monkeypatch):  # noqa: F811
    from axiom.edit.writer import PreconditionError, UnsupportedEdit  # noqa: PLC0415

    engine, files, model_id, base = model
    settings = Settings(files.parent, engine.url.render_as_string(hide_password=False))
    action = edits.propose(engine, files, model_id, _op(engine, base), proposed_by="user")
    edits.approve(engine, action.id, preview_digest=action.preview_digest)

    for exc in (PreconditionError("bad value"), UnsupportedEdit("bad schema")):

        def raise_writer(_engine, _files, _action_id, *, settings=None, error=exc):
            raise error

        monkeypatch.setattr(edits, "apply", raise_writer)
        monkeypatch.setattr(
            isolated, "run", lambda _target, payload, cfg: (edits._apply_task(payload, cfg), None, None)
        )
        with pytest.raises(type(exc)):
            edits.apply_isolated(engine, settings, action.id)
        assert edits.get(engine, action.id).state == "approved"


def test_apply_respects_project_quota(model):  # noqa: F811
    engine, files, model_id, base = model
    small_settings = Settings(
        files.parent, engine.url.render_as_string(hide_password=False), project_quota_mb=1
    )
    with engine.connect() as conn:
        owner_id = edits._project_of(conn, "model", model_id)
        used = revisions.repo.project_bytes(conn, owner_id)
    filler = 1024 * 1024 - used - 10  # leave only 10 bytes free under the 1 MB project quota
    calc = _calculation(engine, owner_id)
    calculations.attach(
        engine, small_settings, owner_id, calc, None, src=io.BytesIO(b"x" * filler), filename="fill.pdf"
    )
    action = edits.propose(engine, files, model_id, _op(engine, base), proposed_by="user")
    edits.approve(engine, action.id, preview_digest=action.preview_digest)
    before = set(files.glob("*.ifc"))
    with pytest.raises(uploads.QuotaExceededError):
        edits.apply_isolated(engine, small_settings, action.id)
    assert edits.get(engine, action.id).state == "approved"
    assert set(files.glob("*.ifc")) == before


def test_attach_leaves_no_orphan_file_when_db_insert_fails(tmp_path, monkeypatch):
    engine, settings, project = _store(tmp_path)
    calc = _calculation(engine, project)

    def boom(*_args, **_kwargs):
        raise RuntimeError("db insert failed")

    monkeypatch.setattr(calculations.repo, "add_file", boom)
    with pytest.raises(RuntimeError, match="db insert failed"):
        calculations.attach(
            engine, settings, project, calc, None, src=io.BytesIO(b"secret"), filename="a.pdf"
        )
    assert not list((settings.files_dir / "calculations").iterdir())
    assert not list(settings.files_dir.glob(".upload-*"))


def test_throttled_user_does_not_block_same_key_for_another_user(tmp_path):
    gate, started = tmp_path / "go", tmp_path / "started"
    shared_gate, shared_started = tmp_path / "shared_go", tmp_path / "shared_started"
    hold: list = []
    u1_shared: list = []
    u2_shared: list = []

    def call(user: int, g: Path, s: Path, n: int, out: list) -> None:
        isolated.requester.set(user)
        try:
            out.append(isolated.call(f"{__name__}:wait_for", g, s, n))
        except isolated.IsolatedError as error:
            out.append(error.code)

    holders = [
        threading.Thread(target=call, args=(11, gate, started, n, hold))
        for n in range(isolated.USER_CHILDREN)
    ]
    for t in holders:
        t.start()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and _starts(started) < isolated.USER_CHILDREN:
        time.sleep(0.05)

    t_u1 = threading.Thread(target=call, args=(11, shared_gate, shared_started, 7, u1_shared))
    t_u1.start()
    time.sleep(0.15)  # user 1 is throttled waiting for a slot; must not hold _inflight for the shared key
    t_u2 = threading.Thread(target=call, args=(12, shared_gate, shared_started, 7, u2_shared))
    t_u2.start()
    while time.monotonic() < deadline and _starts(shared_started) < 1:
        time.sleep(0.05)
    assert _starts(shared_started) == 1
    shared_gate.touch()
    gate.touch()
    for t in (*holders, t_u1, t_u2):
        t.join(30)
    assert u2_shared == [7]
    assert u1_shared == [7]
