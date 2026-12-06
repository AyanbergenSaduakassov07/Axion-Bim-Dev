"""BCF import (P23 T12): round trip with Axiom's own export, foreign topics, hostile zips."""

import io
import re
import zipfile

import pytest
from fastapi.testclient import TestClient

from axiom.api.app import create_app
from axiom.config import Settings
from axiom.report import bcf_import
from axiom.report.bcf import AUTHOR
from axiom.report.bcf_import import BcfError, parse_bcf
from axiom.services import clash, issues
from tests.test_api import V1, _model, _upload, client  # noqa: F401 - client is a fixture
from tests.test_clash_depth import one_model_project  # noqa: F401 - fixture

NEW_GUID = "11111111-2222-3333-4444-555555555555"


def _edit(body: bytes, status: str, comment: str, author: str = "bob@site.example") -> bytes:
    """Rewrite every markup.bcf of an Axiom export: new TopicStatus plus one comment by `author`."""
    out = io.BytesIO()
    xml = (
        f'<Comment Guid="{NEW_GUID}"><Date>2026-12-01T10:00:00Z</Date><Author>{author}</Author>'
        f"<Comment>{comment}</Comment></Comment>"
    )
    with zipfile.ZipFile(io.BytesIO(body)) as src, zipfile.ZipFile(out, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            if name.endswith("markup.bcf"):
                text = data.decode()
                text = re.sub(r'TopicStatus="[^"]*"', f'TopicStatus="{status}"', text)
                if "<Comments>" in text:
                    text = text.replace("<Comments>", f"<Comments>{xml}", 1)
                elif 'VersionId="3.0"' in src.read("bcf.version").decode():
                    text = text.replace("</Topic>", f"<Comments>{xml}</Comments></Topic>", 1)
                else:
                    text = text.replace("</Topic>", f"</Topic>{xml}", 1)
                data = text.encode()
            dst.writestr(name, data)
    return out.getvalue()


def _post(c, mid, body: bytes, **data):
    return c.post(f"{V1}/models/{mid}/issues/bcf", files={"file": ("x.bcf", body)}, data=data)


@pytest.mark.parametrize("fmt", ["bcf", "bcf21"])
def test_round_trip_status_and_comment_survive(client, ifc_path, fmt):  # noqa: F811
    c = client
    mid = _model(c)
    aid = _upload(c, mid, ifc_path("rev1"))["result"]["audit_run_id"]
    body = c.post(f"{V1}/audits/{aid}/reports", params={"format": fmt}).content
    changed = _edit(body, "Closed", "Fixed on site")

    r = _post(c, mid, changed, author="importer")
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["topics"] > 0 and rep["created"] == 0 and rep["updated"] == rep["topics"]
    assert rep["comments_added"] == rep["topics"] and rep["unknown_status"] == []
    assert rep["unmatched_elements"] == []  # every exported viewpoint element is in the model

    issues = c.get(f"{V1}/models/{mid}/issues").json()
    assert len(issues) == rep["topics"] and {i["state"] for i in issues} == {"closed"}
    hists = [c.get(f"{V1}/models/{mid}/issues/{i['identity_key']}/history").json() for i in issues]
    # file-level topics (MVD-001) carry no element; every placed one records it
    hist = next(h for h in hists if any(e["field"] == "element" for e in h))
    assert [(h["field"], h["new"], h["author"]) for h in hist if h["field"] == "comment"] == [
        ("comment", "Fixed on site", "bob@site.example")
    ]

    again = _post(c, mid, changed).json()  # same file twice: no duplicate comments
    assert again["comments_added"] == 0 and again["created"] == 0

    # the comment goes back out on the next export, once, and never as an Axiom-authored echo
    out = c.post(f"{V1}/audits/{aid}/reports", params={"format": fmt}).content
    with zipfile.ZipFile(io.BytesIO(out)) as z:
        markups = [z.read(n).decode() for n in z.namelist() if n.endswith("markup.bcf")]
    assert all(m.count("Fixed on site") == 1 for m in markups)
    assert _post(c, mid, out).json()["comments_added"] == 0


def _foreign_bcf(status="Open", ifc="3cUkl32yn9qRSPvBJVyWYp", version="2.1") -> bytes:
    guid = "aaaaaaaa-0000-0000-0000-000000000001"
    markup = (
        f'<Markup><Topic Guid="{guid}" TopicStatus="{status}"><Title>Door clash</Title>'
        "<AssignedTo>carol</AssignedTo><DueDate>2026-12-24T00:00:00Z</DueDate></Topic>"
        '<Comment Guid="c1"><Date>2026-12-01T09:00:00Z</Date><Author>carol</Author>'
        "<Comment>Please check</Comment></Comment></Markup>"
    )
    view = (
        f'<VisualizationInfo><Components><Selection><Component IfcGuid="{ifc}"/></Selection>'
        "</Components></VisualizationInfo>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("bcf.version", f'<Version VersionId="{version}"/>')
        z.writestr(f"{guid}/markup.bcf", markup)
        z.writestr(f"{guid}/viewpoint.bcfv", view)
    return out.getvalue()


def test_foreign_topic_creates_issue_keeps_unmatched_guid_and_reports_unknown_status(client):  # noqa: F811
    c = client
    mid = _model(c)
    rep = _post(c, mid, _foreign_bcf(status="Resolved")).json()
    assert (rep["created"], rep["updated"], rep["comments_added"]) == (1, 0, 1)
    assert rep["unmatched_elements"] == [
        {"topic": "aaaaaaaa-0000-0000-0000-000000000001", "ifc_guid": "3cUkl32yn9qRSPvBJVyWYp"}
    ]
    assert rep["unknown_status"][0]["status"] == "Resolved"
    (issue,) = c.get(f"{V1}/models/{mid}/issues").json()
    assert (issue["state"], issue["assignee"], issue["due_date"]) == ("open", "carol", "2026-12-24")
    assert issue["note"] == "Door clash"
    hist = c.get(f"{V1}/models/{mid}/issues/{issue['identity_key']}/history").json()
    assert ("element", "3cUkl32yn9qRSPvBJVyWYp") in [(h["field"], h["new"]) for h in hist]  # kept
    assert _post(c, mid, _foreign_bcf(status="In Progress")).json()["updated"] == 1
    assert c.get(f"{V1}/models/{mid}/issues").json()[0]["state"] == "in_progress"


def test_import_needs_a_real_model_and_a_zip(client):  # noqa: F811
    mid = _model(client)
    assert _post(client, 999, _foreign_bcf()).status_code == 404
    assert _post(client, mid, b"not a zip").status_code == 400


def _zip(files: dict[str, str | bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n, d in files.items():
            z.writestr(n, d)
    return out.getvalue()


VERSION = {"bcf.version": '<Version VersionId="3.0"/>'}


def test_parse_reads_both_versions():
    for v in ("2.1", "3.0"):
        version, (t,) = parse_bcf(_foreign_bcf(version=v))
        assert version == v and t.title == "Door clash" and t.comments[0].text == "Please check"


@pytest.mark.parametrize("decl", ["<!DOCTYPE x [<!ENTITY a 'b'>]>", "<!doctype Markup>"])
def test_rejects_doctype_and_entities(decl):
    body = _zip(VERSION | {"t/markup.bcf": f"{decl}<Markup><Topic Guid='t'/></Markup>"})
    with pytest.raises(BcfError, match="DOCTYPE"):
        parse_bcf(body)


@pytest.mark.parametrize("name", ["../evil.xml", "/abs.xml", "a/../../b.xml", "c:/x.xml", "a\\b.xml"])
def test_rejects_path_traversal(name):
    with pytest.raises(BcfError, match="unsafe path"):
        parse_bcf(_zip(VERSION | {name: "x"}))


def test_rejects_too_many_entries_and_too_much_data(monkeypatch):
    body = _zip(VERSION | {f"f{i}.txt": "x" for i in range(5)})
    monkeypatch.setattr(bcf_import, "MAX_ENTRIES", 3)
    with pytest.raises(BcfError, match="too many entries"):
        parse_bcf(body)
    monkeypatch.setattr(bcf_import, "MAX_ENTRIES", 100)
    monkeypatch.setattr(bcf_import, "MAX_UNCOMPRESSED_BYTES", 10)
    with pytest.raises(BcfError, match="expands"):
        parse_bcf(body)


def test_rejects_oversized_xml(monkeypatch):
    monkeypatch.setattr(bcf_import, "MAX_XML_BYTES", 20)
    with pytest.raises(BcfError, match="too large"):
        parse_bcf(_zip(VERSION | {"t/markup.bcf": "<Markup>" + "x" * 50 + "</Markup>"}))


def test_axiom_authored_comments_are_not_reimported():
    assert AUTHOR == "Axiom BIM"  # the echo filter in services.bcf_import keys on this name


def test_clash_topic_round_trip_updates_the_clash_issue(one_model_project):  # noqa: F811
    engine, files, project, model_id = one_model_project
    run_id = clash.run(engine, project, files, model_pairs=[(model_id, model_id)])
    (row,) = clash.results(engine, run_id, offset=0, limit=10)["items"]
    changed = _edit(clash.bcf(engine, run_id), "Closed", "Duct rerouted")
    settings = Settings(data_dir=files.parent, db_url=str(engine.url))
    with TestClient(create_app(settings, run_jobs=False)) as c:
        rep = _post(c, model_id, changed).json()
    assert (rep["created"], rep["updated"], rep["comments_added"]) == (0, 1, 1)
    (issue,) = issues.list_issues(engine, model_id)
    assert issue["identity_key"] == clash.issue_key(row["clash_key"]) and issue["state"] == "closed"
