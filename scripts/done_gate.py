"""IFC audit module "done" gate: machine-checkable exit criteria.

Prints a PASS / FAIL / OWNER-BLOCKED table and exits 1 only if a row FAILs.
It never runs the test suite: row 1 reads a marker written after a human or CI run.
See docs/pilot/done-gate.md.
"""

import importlib
import importlib.util
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PASS, FAIL, OWNER = "PASS", "FAIL", "OWNER-BLOCKED"
Result = tuple[str, str]

MARKER = ".done-gate/suite-green"
PLAN = "docs/p25/w62-ifc-engine-completion-plan.md"
REQUIRED_DOCS = ("docs/pilot/runbook.md", "docs/pilot/scope.ru.md", "docs/pilot/done-gate.md")
README_PATTERNS = {
    "README.md": {
        "clauses": r"(\d+) of (\d+) checkable clauses",
        "documents": r"Register of (\d+) norm documents",
        "bsi": r"(\d+) buildingSMART validation rules",
        "axiom": r"(\d+) (?:deterministic )?Axiom rules",
    },
    "README.ru.md": {
        "clauses": r"(\d+) из (\d+) пунктов, проверяемых по IFC",
        "documents": r"Реестр из (\d+) нормативных документов",
        "bsi": r"(\d+) правил(?:о|а)? валидации buildingSMART",
        "axiom": r"(\d+) (?:детерминированн(?:ых|ое|ые) )?правил(?:о|а)? Axiom",
    },
}


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)


def check_suite_marker(root: Path) -> Result:
    marker = root / MARKER
    if not marker.is_file():
        return FAIL, f"no {MARKER}; run the full suite, then `git rev-parse HEAD > {MARKER}`"
    sha = marker.read_text(encoding="utf-8").strip()
    last = _git(root, "log", "-1", "--format=%H", "--", "src", "tests", "standards", "scripts", "apps")
    if last.returncode or not last.stdout.strip():
        return FAIL, "git history unavailable"
    if _git(root, "merge-base", "--is-ancestor", last.stdout.strip(), sha).returncode:
        return FAIL, f"marker {sha[:8]} predates last code change {last.stdout.strip()[:8]}; rerun the suite"
    return PASS, f"suite green recorded at {sha[:8]}"


def load_stats(root: Path) -> dict[str, int]:
    spec = importlib.util.spec_from_file_location("coverage_stats", root / "scripts/coverage_stats.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.coverage_stats()


def check_readme_counts(root: Path, stats: dict[str, int]) -> Result:
    expected = {
        "clauses": [(str(stats["implemented_clauses"]), str(stats["checkable_clauses"]))],
        "documents": [str(stats["norm_documents"])],
        "bsi": [str(stats["bsi_rules"])] * 2,
        "axiom": [str(stats["axiom_rules"])] * 2,
    }
    bad = []
    for name, patterns in README_PATTERNS.items():
        text = (root / name).read_text(encoding="utf-8")
        bad += [f"{name}:{key}" for key, rx in patterns.items() if re.findall(rx, text) != expected[key]]
    if bad:
        return FAIL, "README differs from register/code: " + ", ".join(bad)
    return (
        PASS,
        f"{stats['implemented_clauses']}/{stats['checkable_clauses']} clauses, "
        f"{stats['norm_documents']} docs, {stats['bsi_rules']} bSI rules",
    )


def check_source_unavailable(register: dict) -> Result:
    """A source_unavailable document may only exist while the register carries a draft label."""
    missing = [d["designation"] for d in register["documents"] if d.get("status") == "source_unavailable"]
    if not missing:
        return PASS, "no source_unavailable documents"
    if register.get("review_status") != "draft":
        return FAIL, f"register not labelled draft but source_unavailable: {', '.join(missing)}"
    return PASS, f"{len(missing)} source_unavailable document(s), register labelled draft"


def check_doctor() -> Result:
    try:
        preflight = importlib.import_module("axiom.preflight")
        cli = importlib.import_module("axiom.cli")
    except Exception as exc:  # any import failure is the finding
        return FAIL, f"import failed: {exc!r}"
    names = {c.name or (c.callback.__name__ if c.callback else "") for c in cli.app.registered_commands}
    if not callable(getattr(preflight, "check_pilot", None)) or "doctor" not in names:
        return FAIL, "axiom.preflight.check_pilot or `axiom doctor` missing"
    return PASS, "axiom.preflight.check_pilot importable, `axiom doctor` registered"


def check_docs(root: Path) -> Result:
    missing = [p for p in REQUIRED_DOCS if not (root / p).is_file()]
    return (FAIL, "missing: " + ", ".join(missing)) if missing else (PASS, ", ".join(REQUIRED_DOCS))


def package_rows(plan: str) -> list[int]:
    """Numbers of the §3 table rows."""
    section = plan.split("## 3.", 1)[1].split("\n## ", 1)[0]
    return [int(m) for m in re.findall(r"^\| (\d+) \|", section, re.M)]


def _numbers(text: str) -> set[int]:
    return {int(n) for n in re.findall(r"#(\d+)", text)}


def package_marks(plan: str) -> tuple[set[int], set[int]]:
    """(done, owner-blocked) from the status blockquote and an optional `Owner-blocked:` line."""
    done: set[int] = set()
    for line in plan.splitlines():
        if line.startswith("> **Status update") and " are implemented" in line:
            done |= _numbers(line.split(" are implemented", 1)[0])
    owner = {n for m in re.findall(r"^Owner-blocked:(.*)$", plan, re.M) for n in _numbers(m)}
    return done, owner


def check_packages(plan: str) -> Result:
    rows = package_rows(plan)
    done, owner = package_marks(plan)
    unmarked = [n for n in rows if n not in done | owner]
    if unmarked:
        listed = ", ".join(f"#{n}" for n in unmarked)
        return FAIL, f"{len(unmarked)}/{len(rows)} rows neither done nor owner-blocked: {listed}"
    return PASS, f"{len(rows)} rows: {len(done)} done, {len(owner)} owner-blocked"


def check_signoff(register: dict) -> Result:
    if register.get("review_status") == "draft":
        return OWNER, "G-10: KZ specialist has not signed off norm-register.yaml (review_status: draft)"
    return PASS, f"register review_status: {register.get('review_status')}"


def evaluate(root: Path = ROOT) -> list[tuple[str, str, str]]:
    register = yaml.safe_load((root / "standards/kz/norm-register.yaml").read_text(encoding="utf-8"))
    plan = (root / PLAN).read_text(encoding="utf-8")
    checks: list[tuple[str, Callable[[], Result]]] = [
        ("Suite green marker", lambda: check_suite_marker(root)),
        ("README counts = register/code", lambda: check_readme_counts(root, load_stats(root))),
        ("source_unavailable has draft label", lambda: check_source_unavailable(register)),
        ("Doctor preflight importable", check_doctor),
        ("Runbook/scope/gate docs exist", lambda: check_docs(root)),
        ("W62 §3 packages done or owner-blocked", lambda: check_packages(plan)),
        ("KZ specialist sign-off (G-10)", lambda: check_signoff(register)),
    ]
    rows = []
    for name, fn in checks:
        try:
            status, reason = fn()
        except Exception as exc:  # a crashing check must FAIL, not hide
            status, reason = FAIL, f"check crashed: {exc!r}"
        rows.append((name, status, reason))
    return rows


def main() -> int:
    rows = evaluate()
    width = max(len(r[0]) for r in rows)
    for name, status, reason in rows:
        print(f"{name:<{width}}  {status:<13}  {reason}")
    return 1 if any(s == FAIL for _, s, _ in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
