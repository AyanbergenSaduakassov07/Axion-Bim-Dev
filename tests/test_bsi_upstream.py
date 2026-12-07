"""Exercise the upstream check with fake GitHub REST responses."""

import io
import json
from urllib.error import HTTPError

import pytest

from axiom.rules.bsi import PINNED_SHA
from scripts import bsi_upstream

HEAD = "f" * 40
PORT = "features/rules/IFC/IFC101_Only-official-ifc-versions-allowed.feature"
ALIGNMENT = "features/rules/ALB/ALB002_Alignment-layout-relationships.feature"
UNPORTED = "features/rules/SPS/SPS004_Example.feature"
ADDED = "features/rules/IFC/IFC999_New.feature"
RENAMED = "features/rules/IFC/IFC101_Renamed.feature"
OLD_BLOB, NEW_BLOB = "a" * 40, "b" * 40


def tree(files):
    return {
        "truncated": False,
        "tree": [{"path": path, "type": "blob", "sha": sha} for path, sha in files.items()],
    }


@pytest.fixture
def fake_github(monkeypatch):
    def install(pinned, upstream):
        responses = {
            "/git/ref/heads/main": {"object": {"sha": HEAD}},
            f"/git/trees/{PINNED_SHA}?recursive=1": pinned,
            f"/git/trees/{HEAD}?recursive=1": upstream,
        }
        requests = []

        def open_request(request, *, timeout):
            url = request.full_url
            prefix = "https://api.github.com/repos/buildingSMART/ifc-gherkin-rules"
            assert url.startswith(prefix)
            assert timeout > 0
            requests.append(request)
            return io.BytesIO(json.dumps(responses[url.removeprefix(prefix)]).encode())

        monkeypatch.setattr(bsi_upstream, "urlopen", open_request)
        return requests

    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    return install


@pytest.mark.parametrize(
    ("pinned", "upstream", "category", "paths", "status"),
    [
        ({PORT: OLD_BLOB}, {PORT: OLD_BLOB, ADDED: NEW_BLOB}, "added", [ADDED], 0),
        ({PORT: OLD_BLOB}, {PORT: NEW_BLOB}, "changed_ported", [PORT], 1),
        ({ALIGNMENT: OLD_BLOB}, {ALIGNMENT: NEW_BLOB}, "changed_ported", [ALIGNMENT], 1),
        ({UNPORTED: OLD_BLOB}, {UNPORTED: NEW_BLOB}, "changed_unported", [UNPORTED], 0),
        ({PORT: OLD_BLOB}, {}, "removed", [PORT], 1),
        ({UNPORTED: OLD_BLOB}, {}, "removed", [UNPORTED], 0),
        ({PORT: OLD_BLOB}, {RENAMED: OLD_BLOB}, "added", [], 0),
        ({PORT: OLD_BLOB}, {RENAMED: NEW_BLOB}, "changed_ported", [RENAMED], 1),
    ],
)
def test_rule_changes(fake_github, tmp_path, capsys, *, pinned, upstream, category, paths, status):
    requests = fake_github(tree(pinned), tree(upstream))
    report_path = tmp_path / "report.json"

    assert bsi_upstream.main(["--json", str(report_path)]) == status

    expected = {"added": [], "changed_ported": [], "changed_unported": [], "removed": []}
    expected[category] = paths
    assert json.loads(report_path.read_text()) == {"pinned_sha": PINNED_SHA, "upstream_sha": HEAD, **expected}
    output = capsys.readouterr().out
    assert PINNED_SHA in output and HEAD in output
    assert "Changed (ported)" in output and "Changed (not ported)" in output
    assert all(request.get_header("Authorization") is None for request in requests)


def test_ignores_files_outside_rule_features(fake_github, tmp_path):
    upstream = tree(
        {"features/examples/IFC999_Outside.feature": NEW_BLOB, "features/rules/notes.md": NEW_BLOB}
    )
    upstream["tree"].append(
        {"path": "features/rules/IFC/IFC999_Dir.feature", "type": "tree", "sha": NEW_BLOB}
    )
    fake_github(tree({}), upstream)
    report_path = tmp_path / "report.json"

    assert bsi_upstream.main(["--json", str(report_path)]) == 0
    assert json.loads(report_path.read_text())["added"] == []


def test_api_error(monkeypatch, tmp_path, caplog):
    def rate_limit(request, *, timeout):
        assert request.get_header("Authorization") == "Bearer example-token"
        raise HTTPError(request.full_url, 403, "rate limited", {}, None)

    monkeypatch.setenv("GITHUB_TOKEN", "example-token")
    monkeypatch.setattr(bsi_upstream, "urlopen", rate_limit)
    report_path = tmp_path / "report.json"

    assert bsi_upstream.main(["--json", str(report_path)]) == 2
    assert "403" in json.loads(report_path.read_text())["error"]
    assert "403" in caplog.text
    assert "example-token" not in caplog.text


def test_truncated_tree_is_an_api_error(fake_github, caplog):
    fake_github(tree({PORT: OLD_BLOB}), {"truncated": True, "tree": []})

    assert bsi_upstream.main([]) == 2
    assert "truncated" in caplog.text
