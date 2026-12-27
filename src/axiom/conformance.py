"""Bounded local IFC conformance check (P15 Task 4): ifcopenshell.validate in a time-limited worker.

The result says which layers ran and which did not. An empty assertion list means "no violation
found in the layers that ran", never "valid IFC". See docs/validation-adapter-decision.md.
"""

from __future__ import annotations

import errno
import json
import re
import resource
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import ifcopenshell
from ifcopenshell import ifcopenshell_wrapper as wrapper

from axiom.config import Settings
from axiom.extract import file_sha256
from axiom.jobs.runner import _limit_memory
from axiom.rules.anchor import object_owners

ADAPTER = "ifcopenshell.validate"
SCHEMA_LAYER = "schema"  # header, types, cardinalities, inverses, IfcRoot.UR1, GlobalId encoding
EXPRESS_ERROR_LAYER = "express_error"  # an EXPRESS rule raised before reaching a verdict; never relaxed
_CRASH = "EXPRESS rule did not finish: "
EXPRESS_LAYER = "express_rules"  # where rules, global rules, simple type rules (EXPRESS functions)
NOT_CHECKED = ("strict_step_syntax", "buildingsmart_normative_rules", "industry_practice")
MAX_ASSERTIONS = 500
MAX_MESSAGE = 400
_RULE = re.compile(r"Rule (\S+?):")
_INSTANCE = re.compile(r"For instance:\s*(?:#\d+\s*=\s*)?(\w+)\(")  # header/instance-only messages
_UNSUPPORTED = "Unsupported schema:"

Status = Literal["completed", "unsupported", "error"]


@dataclass(frozen=True)
class Assertion:
    rule: str  # violated rule (IfcRoot.UR1, IfcUniqueQuantityNames) or attribute
    layer: str
    step_id: int | None
    global_id: str | None
    message: str
    empty_aggregate: bool = False


@dataclass(frozen=True)
class ConformanceResult:
    adapter: str
    adapter_version: str
    source_sha256: str | None
    schema: str | None
    status: Status
    assertions: tuple[Assertion, ...]
    assertions_total: int
    resources: dict[str, float]
    layers_checked: tuple[str, ...]
    layers_not_checked: tuple[str, ...]
    error: str | None = None


def validate_file(
    path: Path, *, timeout_s: float, express_rules: bool = True, mem_mb: int = 8192
) -> ConformanceResult:
    """Validate one IFC in a child process. Timeout, crash or exception -> status error."""
    layers = (SCHEMA_LAYER, EXPRESS_LAYER) if express_rules else (SCHEMA_LAYER,)
    skipped = NOT_CHECKED if express_rules else (EXPRESS_LAYER, *NOT_CHECKED)
    sha = file_sha256(path) if path.is_file() else None
    settings = Settings(data_dir=path.parent, db_url="", job_timeout_s=timeout_s, job_mem_mb=mem_mb)
    payload = {"path": str(path), "express_rules": express_rules}
    value, err = _subprocess(payload, settings)
    if err is not None or value is None:
        return _failed(sha, None, "error", err or "no result", (*layers, *skipped))
    if value["unsupported"]:
        return _failed(sha, value["schema"], "unsupported", value["unsupported"], (*layers, *skipped))
    found = tuple(Assertion(**a) for a in value["assertions"])
    return ConformanceResult(
        ADAPTER,
        ifcopenshell.version,
        sha,
        value["schema"],
        "completed",
        found[:MAX_ASSERTIONS],
        len(found),
        value["resources"],
        layers,
        skipped,
    )


def _subprocess(payload: dict, settings: Settings) -> tuple[dict | None, str | None]:
    """Use a dedicated result file so native validator stdout cannot corrupt the protocol."""
    with tempfile.TemporaryDirectory(prefix="axiom-conformance-") as scratch:
        result = Path(scratch) / "result.json"
        command = [
            sys.executable,
            "-X",
            "faulthandler",
            "-m",
            "axiom.conformance",
            payload["path"],
            str(int(payload["express_rules"])),
            str(settings.job_mem_mb),
            str(result),
        ]
        try:
            proc = subprocess.run(
                command,
                timeout=settings.job_timeout_s,
                check=False,
                stdout=subprocess.DEVNULL,
                close_fds=False,  # posix_spawn, not fork: see jobs.runner._run
            )
            if proc.returncode == errno.ENOSPC:
                raise OSError(errno.ENOSPC, "could not write validator result")
            if proc.returncode != 0:
                source = Path(payload["path"])
                if not source.is_file():
                    return None, f"file not found: {source.name}"  # no machine path in the manifest
                return None, "the processing worker crashed (the file may be malformed or too large)"
            return json.loads(result.read_text()), None
        except subprocess.TimeoutExpired:
            return None, f"exceeded the time limit of {settings.job_timeout_s:g} s"
        except (OSError, json.JSONDecodeError) as e:
            if isinstance(e, OSError) and e.errno == errno.ENOSPC:
                raise
            return None, f"validator result unavailable: {e}"


def _failed(
    sha: str | None, schema: str | None, status: Status, error: str, not_checked: tuple[str, ...]
) -> ConformanceResult:
    return ConformanceResult(
        ADAPTER, ifcopenshell.version, sha, schema, status, (), 0, {}, (), not_checked, error
    )


def _worker(payload: dict, _settings: Settings) -> dict:
    """Runs in the child process. Returns only JSON-serialisable plain data."""
    import ifcopenshell.validate  # noqa: PLC0415

    path = payload["path"]
    if not Path(path).is_file():
        raise ValueError(f"file not found: {Path(path).name}")  # no machine path in the hashed manifest
    started = time.perf_counter()
    schema = _header_schema(path)
    logger = ifcopenshell.validate.json_logger()
    _tag_rule_crashes()
    ifcopenshell.validate.validate(path, logger, express_rules=payload["express_rules"])
    messages = [str(s.get("message", "")) for s in logger.statements]
    unsupported = next((m for m in messages if m.startswith(_UNSUPPORTED)), None)
    return {
        "schema": schema,
        "unsupported": unsupported,
        "assertions": _report_on_owners(path, [_assertion(s) for s in logger.statements])
        if not unsupported
        else [],
        "resources": {"seconds": round(time.perf_counter() - started, 3), "peak_rss_mb": _peak_mb()},
    }


def _header_schema(path: str) -> str | None:
    import ifcopenshell.simple_spf  # noqa: PLC0415

    try:
        return ifcopenshell.simple_spf.open(path, only_header=True).header.file_schema.schema_identifiers[0]
    except Exception:  # noqa: BLE001 -- a broken header is reported by the validator itself
        return None


def _tag_rule_crashes() -> None:
    """IfcOpenShell logs any exception in a rule like a violation; mark the non-assertion ones."""
    from ifcopenshell.express import rule_executor  # noqa: PLC0415

    base = getattr(rule_executor.error, "base", rule_executor.error)

    def tagged(name, definition, violation, *rest):
        exc = sys.exc_info()[0]  # called inside the executor's except block
        if exc is not None and not issubclass(exc, AssertionError):
            violation = f"{_CRASH}{exc.__name__}: {violation}"
        return base(name, definition, violation, *rest)

    tagged.base = base
    rule_executor.error = tagged


def _layer(s: Mapping, message: str) -> str:
    if s.get("type", "schema") == "schema":
        return SCHEMA_LAYER
    return EXPRESS_ERROR_LAYER if _CRASH in message else EXPRESS_LAYER


def _empty_aggregate(s: Mapping, message: str) -> bool:
    inst, name = s.get("instance"), s.get("attribute")
    if not isinstance(inst, ifcopenshell.entity_instance):
        # IfcOpenShell's header diagnostics carry no instance or attribute in the logger state.
        return message.startswith("For instance:\n    FILE_") and message.endswith(
            "\n    Current value type: EMPTY LIST\n"
        )
    # The logger can retain an old attribute name on unrelated schema diagnostics.
    if not name or not message.startswith("With attribute:\n") or getattr(inst, name, None) != ():
        return False
    schema = wrapper.schema_by_name(inst.is_a(True).split(".", 1)[0])
    entity = schema.declaration_by_name(inst.is_a()).as_entity()
    attr_type = entity.all_attributes()[inst.get_argument_index(name)].type_of_attribute()
    while isinstance(attr_type, (wrapper.named_type, wrapper.type_declaration)):
        attr_type = attr_type.declared_type()
    return isinstance(attr_type, wrapper.aggregation_type) and attr_type.bound1() > 0


def _assertion(s: Mapping) -> dict:
    inst = s.get("instance")
    is_inst = isinstance(inst, ifcopenshell.entity_instance)
    gid = inst.GlobalId if is_inst and inst.is_a("IfcRoot") else None
    message = str(s.get("message", ""))
    rule = _RULE.search(message)
    instance = _INSTANCE.search(message)  # fallback only: keeps existing identity keys stable
    fallback = instance.group(1) if instance else (message.splitlines() or [""])[0]
    rule_name = rule.group(1) if rule else str(s.get("attribute") or fallback)
    if message.startswith("On instance:\n") and "\nIfcGloballyUniqueId base64 validation:\n" in message:
        rule_name = "GlobalId"
    layer = _layer(s, message)
    return {
        "rule": rule_name,
        "layer": layer,
        "step_id": inst.id() if is_inst else None,
        "global_id": gid if isinstance(gid, str) else None,  # a broken file can hold any value here
        "message": message[:MAX_MESSAGE],
        "empty_aggregate": layer == SCHEMA_LAYER and _empty_aggregate(s, message),
        "owned": bool(is_inst and gid and not inst.is_a("IfcObjectDefinition")),
    }


def _report_on_owners(path: str, assertions: list[dict]) -> list[dict]:
    """Exporters regenerate set/relationship GlobalIds: report those on the stable owning object.

    The validator's own file is gone by now (its instances lose their inverses), so reopen it.
    """
    if not any(a["owned"] for a in assertions):
        return [{k: v for k, v in a.items() if k != "owned"} for a in assertions]
    model = ifcopenshell.open(path)
    return [
        {k: v for k, v in a.items() if k != "owned"}
        | (
            # no owning object: the set/rel GlobalId is volatile, so group under the rule alone
            {"global_id": next(iter(object_owners(model.by_id(a["step_id"]))), None)} if a["owned"] else {}
        )
        for a in assertions
    ]


def _peak_mb() -> float:
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(rss / (1e6 if sys.platform == "darwin" else 1e3), 1)  # bytes on macOS, KB on Linux


if __name__ == "__main__":
    source, express, memory, target = sys.argv[1:]
    child_settings = Settings(data_dir=Path(source).parent, db_url="", job_mem_mb=int(memory))
    _limit_memory(child_settings.job_mem_mb)
    child_payload = {"path": source, "express_rules": bool(int(express))}
    result = json.dumps(_worker(child_payload, child_settings))
    try:
        Path(target).write_text(result)
    except OSError as e:
        if e.errno == errno.ENOSPC:
            sys.exit(errno.ENOSPC)
        raise
