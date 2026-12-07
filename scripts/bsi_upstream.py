"""Check buildingSMART rule drift and optionally save the report with --json PATH."""

import argparse
import json
import logging
import os
import re
from http.client import HTTPException
from pathlib import Path, PurePosixPath
from urllib.request import Request, urlopen

from axiom.rules.bsi import BSI_RULES, PINNED_SHA
from axiom.rules.bsi_alignment import BSI_ALIGNMENT_RULES
from axiom.rules.bsi_georef import BSI_GEOREF_RULES
from axiom.rules.bsi_psets import BSI_PSET_RULES
from axiom.rules.bsi_representation import BSI_REPRESENTATION_RULES
from axiom.rules.bsi_semantics import BSI_SEMANTICS_RULES

API = "https://api.github.com/repos/buildingSMART/ifc-gherkin-rules"
PORTED = {
    meta.id.removeprefix("bSI-")
    for rules in (
        BSI_RULES,
        BSI_ALIGNMENT_RULES,
        BSI_GEOREF_RULES,
        BSI_PSET_RULES,
        BSI_REPRESENTATION_RULES,
        BSI_SEMANTICS_RULES,
    )
    for meta, _ in rules
}
LABELS = {
    "added": "Added",
    "changed_ported": "Changed (ported)",
    "changed_unported": "Changed (not ported)",
    "removed": "Removed",
}
log = logging.getLogger(__name__)


def github_json(endpoint: str) -> dict:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Axiom-bsi-upstream"}
    if token := os.environ.get("GITHUB_TOKEN"):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", token):
            raise ValueError("GITHUB_TOKEN contains invalid characters")
        headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(f"{API}{endpoint}", headers=headers), timeout=20) as response:
        return json.load(response)


def git_sha(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("GitHub returned an invalid Git SHA")
    return value


def rule_id(path: str) -> str:
    candidate = PurePosixPath(path).stem.split("_", 1)[0]
    return candidate if re.fullmatch(r"[A-Z]+[0-9]+", candidate) else path


def rule_files(commit_sha: str) -> dict[str, tuple[str, str]]:
    response = github_json(f"/git/trees/{commit_sha}?recursive=1")
    if response["truncated"] is not False:
        raise ValueError(f"GitHub returned a truncated tree for {commit_sha}")
    if not isinstance(entries := response["tree"], list):
        raise ValueError(f"GitHub returned an invalid tree for {commit_sha}")

    files = {}
    for entry in entries:
        path = entry["path"]
        if not isinstance(path, str):
            raise ValueError(f"GitHub returned an invalid tree path for {commit_sha}")
        if entry["type"] != "blob" or not path.startswith("features/rules/") or not path.endswith(".feature"):
            continue
        rid = rule_id(path)
        if rid in files:
            raise ValueError(f"GitHub tree for {commit_sha} has multiple features for {rid}")
        files[rid] = (path, git_sha(entry["sha"]))
    return files


def compare_rules(
    pinned: dict[str, tuple[str, str]], upstream: dict[str, tuple[str, str]]
) -> dict[str, list[str]]:
    changed = {rid for rid in pinned.keys() & upstream.keys() if pinned[rid][1] != upstream[rid][1]}
    return {
        "added": sorted(upstream[rid][0] for rid in upstream.keys() - pinned.keys()),
        "changed_ported": sorted(upstream[rid][0] for rid in changed & PORTED),
        "changed_unported": sorted(upstream[rid][0] for rid in changed - PORTED),
        "removed": sorted(pinned[rid][0] for rid in pinned.keys() - upstream.keys()),
    }


def print_summary(upstream_sha: str, changes: dict[str, list[str]]) -> None:
    print(f"Pinned SHA    {PINNED_SHA}")
    print(f"Upstream HEAD {upstream_sha}")
    print(f"\n{'Change':<22} {'Count':>5}  Rules")
    for category, label in LABELS.items():
        paths = changes[category]
        rules = ", ".join(sorted(map(rule_id, paths))) or "–"
        print(f"{label:<22} {len(paths):>5}  {rules}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, metavar="PATH", help="write the JSON report to PATH")
    args = parser.parse_args(argv)
    report: dict[str, str | list[str]] = {"pinned_sha": PINNED_SHA}
    try:
        upstream_sha = git_sha(github_json("/git/ref/heads/main")["object"]["sha"])
        report["upstream_sha"] = upstream_sha
        pinned = rule_files(PINNED_SHA)
        upstream = pinned if upstream_sha == PINNED_SHA else rule_files(upstream_sha)
    except (HTTPException, KeyError, OSError, TypeError, ValueError) as error:
        log.error("GitHub API check failed: %s", error)
        report["error"] = str(error)
        status = 2
    else:
        changes = compare_rules(pinned, upstream)
        report.update(changes)
        print_summary(upstream_sha, changes)
        removed_ported = PORTED.intersection(map(rule_id, changes["removed"]))
        status = int(bool(changes["changed_ported"] or removed_ported))

    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
