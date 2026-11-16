"""Content-based audit provenance. No timestamps, paths or customer names enter build identity."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from axiom import __version__
from axiom.extract.snapshot import RevisionMeta
from axiom.rules.engine import AuditOutput
from axiom.score import ScoringConfig


def content_hash(value: dict) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def source_fingerprint(root: Path) -> str:
    """Hash all shipped Python/config content, including rule helpers and opt-in geometry."""
    files = {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and path.suffix in {".py", ".yaml"} and "__pycache__" not in path.parts
    }
    return content_hash(files)


def runtime_identity() -> dict:
    package = Path(__file__).resolve().parent
    lock = package.parent.parent / "uv.lock"
    dependencies = {}
    for name in ("ifcopenshell", "ifctester", "numpy", "pydantic", "sqlalchemy", "bcf-client"):
        try:
            dependencies[name] = version(name)
        except PackageNotFoundError:
            dependencies[name] = None
    return {
        "source_sha256": source_fingerprint(package),
        "lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest() if lock.is_file() else None,
        "dependencies": dependencies,
    }


def build_manifest(
    meta: RevisionMeta,
    output: AuditOutput,
    config: ScoringConfig,
    runtime: dict,
    *,
    ids_hash: str | None,
    conformance: dict | None = None,
) -> dict:
    rules = sorted((asdict(rule) for rule in output.rules), key=lambda rule: rule["id"])
    # Scoring patterns are first-match-wins; unlike ordinary JSON objects their order is semantic.
    scoring = {**config.model_dump(), "rules": list(config.rules.items())}
    payload = {
        "schema_version": 1,
        "file_sha256": meta.file_sha256,
        "ifc_schema": meta.schema_name,
        "engine_version": __version__,
        "ids_hash": ids_hash,
        # timing/memory vary per run, so they stay out of the content hash
        "conformance": {k: v for k, v in conformance.items() if k != "resources"} if conformance else None,
        "rules": rules,
        "effective_rules_sha256": content_hash({"rules": rules, "source": runtime["source_sha256"]}),
        "scoring_config": scoring,
        "scoring_config_sha256": content_hash(scoring),
        "build": {key: runtime[key] for key in ("source_sha256", "lock_sha256")},
        "dependencies": runtime["dependencies"],
    }
    return {**payload, "sha256": content_hash(payload)}
