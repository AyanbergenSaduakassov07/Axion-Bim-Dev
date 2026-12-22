import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("done_gate", ROOT / "scripts/done_gate.py")
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)

PLAN = """> **Status update (x):** Packages #1, #3 and #4 are implemented. Remaining need the owner.

## 3. Work packages

| # | Package |
|---|---|
| 1 | a |
| 2 | b |
| 3 | c |
| 4 | d |

## 4. Owner-only
"""


def test_packages_fail_on_unmarked_row() -> None:
    status, reason = gate.check_packages(PLAN)
    assert status == gate.FAIL
    assert "#2" in reason


def test_packages_pass_when_owner_blocked_marked() -> None:
    assert gate.check_packages(PLAN + "\nOwner-blocked: #2\n")[0] == gate.PASS


def test_source_unavailable_needs_draft_label() -> None:
    docs = [{"designation": "X", "status": "source_unavailable"}]
    assert gate.check_source_unavailable({"review_status": "draft", "documents": docs})[0] == gate.PASS
    assert gate.check_source_unavailable({"review_status": "verified", "documents": docs})[0] == gate.FAIL


def test_signoff_is_owner_blocked_while_draft() -> None:
    assert gate.check_signoff({"review_status": "draft"})[0] == gate.OWNER
    assert gate.check_signoff({"review_status": "verified"})[0] == gate.PASS


def test_readme_counts_mismatch_fails(tmp_path: Path) -> None:
    stats = {
        "implemented_clauses": 1,
        "checkable_clauses": 2,
        "norm_documents": 3,
        "bsi_rules": 4,
        "axiom_rules": 5,
    }
    en = (
        "1 of 2 checkable clauses. Register of 3 norm documents. "
        "4 buildingSMART validation rules, 4 buildingSMART validation rules. 5 Axiom rules, 5 Axiom rules"
    )
    ru = (
        "1 из 2 пунктов, проверяемых по IFC. Реестр из 3 нормативных документов. "
        "4 правил валидации buildingSMART, 4 правил валидации buildingSMART. 5 правил Axiom, 5 правил Axiom"
    )
    (tmp_path / "README.md").write_text(en, encoding="utf-8")
    (tmp_path / "README.ru.md").write_text(ru, encoding="utf-8")
    assert gate.check_readme_counts(tmp_path, stats)[0] == gate.PASS
    assert gate.check_readme_counts(tmp_path, {**stats, "bsi_rules": 9})[0] == gate.FAIL


def _git(path: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=path,
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.strip()


def test_suite_marker_missing_stale_and_fresh(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / "src").mkdir()
    (tmp_path / "src/a.py").write_text("1")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "one")
    first = _git(tmp_path, "rev-parse", "HEAD")
    assert gate.check_suite_marker(tmp_path)[0] == gate.FAIL  # no marker
    (tmp_path / ".done-gate").mkdir()
    (tmp_path / gate.MARKER).write_text(first)
    assert gate.check_suite_marker(tmp_path)[0] == gate.PASS
    (tmp_path / "src/a.py").write_text("2")
    _git(tmp_path, "commit", "-qam", "two")
    assert gate.check_suite_marker(tmp_path)[0] == gate.FAIL  # code changed after marker
    (tmp_path / gate.MARKER).write_text(_git(tmp_path, "rev-parse", "HEAD"))
    assert gate.check_suite_marker(tmp_path)[0] == gate.PASS


def test_real_repo_rows_and_exit_code(capsys: pytest.CaptureFixture[str]) -> None:
    rows = gate.evaluate()
    assert len(rows) == 7
    assert {s for _, s, _ in rows} <= {gate.PASS, gate.FAIL, gate.OWNER}
    assert gate.main() == (1 if any(s == gate.FAIL for _, s, _ in rows) else 0)
    assert "Suite green marker" in capsys.readouterr().out
